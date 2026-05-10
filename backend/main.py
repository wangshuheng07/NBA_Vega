"""
NBA GM Agent - FastAPI Backend
提供球员评估REST接口 + Claude驱动的聊天agent
"""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import os
import json
import anthropic

from valuation import SnapshotProvider, evaluate_player

app = FastAPI(title="NBA GM Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

provider = SnapshotProvider()
client = anthropic.Anthropic()  # 自动读取 ANTHROPIC_API_KEY

# ============================================================
# REST 接口 - 直接获取结构化估值
# ============================================================

@app.get("/api/players")
def list_players():
    """返回所有球员列表(用于前端搜索/下拉)"""
    players = provider.all_players()
    return [{
        "id": p["id"],
        "name": p["name"],
        "team": p["team"],
        "position": p["position"],
        "age": p["age"],
        "current_aav": p["contract"]["current_aav"],
        "archetype": p["role_archetype"],
    } for p in players]


@app.get("/api/evaluate/{player_id}")
def evaluate(player_id: str):
    result = evaluate_player(player_id, provider)
    if not result:
        raise HTTPException(404, f"Player not found: {player_id}")
    return result.to_dict()


# ============================================================
# 聊天 Agent - 用 Claude 做自然语言对话 + tool use
# ============================================================

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    messages: List[ChatMessage]

# Claude tool 定义
TOOLS = [
    {
        "name": "evaluate_player_salary",
        "description": (
            "评估指定NBA球员的合理薪资范围,使用四种方法论:$/win生产力法、"
            "角色市场对比法、年龄曲线投射法、风险调整法。返回完整估值区间、"
            "各方法详细推理、合同性价比评级和警示要点。"
            "用户问'X值多少钱'、'X该签多少'、'X的合同是不是亏'等问题时调用此工具。"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "player_name_or_id": {
                    "type": "string",
                    "description": "球员姓名或ID,支持模糊匹配,如 'Luka', 'Jokic', 'wembanyama'"
                }
            },
            "required": ["player_name_or_id"]
        }
    },
    {
        "name": "list_available_players",
        "description": "列出当前数据库中所有可评估的球员。当用户问'你能评估谁'或不知道有哪些球员可选时调用。",
        "input_schema": {"type": "object", "properties": {}}
    },
    {
        "name": "compare_players",
        "description": "并列评估并比较多个球员的估值,适合交易、合同对比、续约决策场景。",
        "input_schema": {
            "type": "object",
            "properties": {
                "players": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "要对比的球员名字或ID列表(2-4人)"
                }
            },
            "required": ["players"]
        }
    }
]


def execute_tool(name: str, args: dict) -> dict:
    """实际执行tool调用"""
    if name == "evaluate_player_salary":
        result = evaluate_player(args["player_name_or_id"], provider)
        if not result:
            return {"error": f"Player not found: {args['player_name_or_id']}"}
        return result.to_dict()

    if name == "list_available_players":
        return {"players": [
            {"name": p["name"], "team": p["team"], "age": p["age"],
             "archetype": p["role_archetype"]}
            for p in provider.all_players()
        ]}

    if name == "compare_players":
        results = []
        for q in args["players"]:
            r = evaluate_player(q, provider)
            if r: results.append(r.to_dict())
            else: results.append({"error": f"Player not found: {q}"})
        return {"comparison": results}

    return {"error": f"Unknown tool: {name}"}


SYSTEM_PROMPT = """你是NBA球队总经理(GM)的薪资评估顾问。你的任务是用专业但直白的方式,
帮GM理解每个球员的合理薪资范围、合同性价比和谈判策略。

工作风格:
- **数据驱动**:始终调用 evaluate_player_salary 工具获取真实估值,不要凭印象编造数字
- **场景敏感**:根据用户问的是续约、交易、自由市场签约,给出对应建议(年限、激励条款、不可交易条款等)
- **直说不绕弯**:GM需要的是"该不该签、签多少、签多久"的明确建议,不是模糊的"看情况"
- **要点突出**:用 markdown bullet points 列出关键判断,避免冗长段落
- **承认局限**:估值是参考区间不是精确值,涉及个人/家庭/球队化学反应等无形因素时要点明
- 中文回答(用户用中文)

工具使用规则:
- 用户提到任何具体球员 → 立即调用工具,不要先回答再调用
- 多个球员对比 → 用 compare_players 一次性调用,而不是多次单独调用
- 用户不确定有哪些球员 → 用 list_available_players

回答格式建议:
1. 先给核心结论(估值区间、性价比、建议年限)
2. 再展开关键推理(哪种方法权重高,为什么)
3. 最后给可执行建议(谈判要点、风险条款、备选方案)
"""


@app.post("/api/chat")
def chat(req: ChatRequest):
    """聊天接口 - 处理多轮对话和tool use"""
    # 转换消息格式
    msgs = [{"role": m.role, "content": m.content} for m in req.messages]

    # Agent loop - 处理tool_use循环直到收敛
    max_iterations = 8
    for _ in range(max_iterations):
        response = client.messages.create(
            model="claude-sonnet-4-5",
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=msgs,
        )

        # 把assistant响应加到对话
        msgs.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "tool_use":
            # 执行所有tool calls
            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    result = execute_tool(block.name, block.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(result, ensure_ascii=False)
                    })
            msgs.append({"role": "user", "content": tool_results})
            continue

        # end_turn / stop_sequence - 收集最终文本
        final_text = "\n".join(
            b.text for b in response.content if hasattr(b, 'text') and b.type == "text"
        )

        # 提取本轮使用的工具调用,前端可视化
        tool_calls_made = []
        for m in msgs:
            if m["role"] == "assistant" and isinstance(m["content"], list):
                for b in m["content"]:
                    if hasattr(b, 'type') and b.type == "tool_use":
                        tool_calls_made.append({"name": b.name, "input": b.input})

        return {
            "reply": final_text,
            "tool_calls": tool_calls_made,
        }

    raise HTTPException(500, "Agent did not converge")


@app.get("/")
def health():
    return {"status": "ok", "players_loaded": len(provider.all_players())}
