# The Front Office — NBA GM Salary Agent (MVP)

一个面向 NBA 球队 GM 的薪资评估 agent。Web 应用 + 聊天 agent 双形态。

## 核心能力

四种估值方法并行计算,输出**薪资区间**而不是单点数字:

1. **$/Win 生产力法** — 用 VORP 和 Win Shares 折算胜场,乘以联盟 $/win 价值($3.2M-$4.3M),顶级球员加超新星溢价
2. **角色市场对比法** — 按 archetype family 找可比球员,综合市场行情和生产力调整
3. **年龄曲线投射法** — 4 年合同期的平均价值,按年龄/走势衰减
4. **风险与适配调整法** — 伤病风险、合同末期年龄风险、球队体系适配溢价

输出包括:估值区间 (低/中/高)、合同性价比评级 (A+ 到 F)、每方法详细推理、警示要点(年龄风险、伤病、超出顶薪等)、合同年限建议。

## 架构

```
nba-gm-agent/
├── backend/
│   ├── valuation.py    # 估值引擎 (4种方法 + DataProvider抽象)
│   ├── main.py          # FastAPI + Claude agent loop
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.jsx      # 三栏布局: 球员索引 + 聊天 + 估值仪表盘
│   │   ├── main.jsx
│   │   └── index.css    # editorial/sports-almanac 主题
│   └── package.json     # React + Vite + Tailwind + Recharts
└── data/
    └── players.json     # 30 名代表性球员快照
```

`DataProvider` 是数据源抽象——MVP 用 `SnapshotProvider` 加载 JSON 快照,Phase 2 可无缝替换为 `BBRefProvider` (basketball-reference 爬虫) + `SpotracProvider` (合同库)。

## 启动

### 1. 后端
```bash
cd backend
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...
uvicorn main:app --reload --port 8000
```

### 2. 前端
```bash
cd frontend
npm install
npm run dev
# 访问 http://localhost:5173
```

Vite dev server 会自动代理 `/api/*` 到 `localhost:8000`。

## 关键设计决策

**为什么估值是区间不是单点?**
GM 的实际谈判从来没有"$28M is correct"这种东西。区间反映了不同方法论的合理分歧;聊天 agent 会基于场景告诉你应该靠近哪一端。

**为什么不实时爬数据?**
basketball-reference 和 Spotrac 都对爬虫不友好,生产环境需要代理池才稳定。MVP 阶段把精力放在评估逻辑而不是数据管道。30 名球员的快照足以验证四种方法 + 各种 archetype + 各种合同状态。

**为什么 archetype 分这么细?**
NBA 市场对不同角色的定价是分层的:3D 侧翼、组织后卫、空间型内线各有市场溢价;独角兽型(Wemby)有稀缺性溢价,独立中距离持球(Ingram)在现代篮球里折价。`ROLE_PREMIUM` 字典就是这个市场认知。

**为什么 agent 用 tool use?**
让 Claude 自由发挥估值会幻觉数字。Tool use 强制走估值引擎,Claude 只做"把结构化结果转成 GM 语言"的工作。前端会展示每个 tool call,用户能看到 agent 真的算了。

## Phase 2 扩展点

- 数据接入:`BBRefProvider` + `SpotracProvider` (替换 SnapshotProvider 即可,接口已抽象)
- 机器学习模型:加第五种估值方法 (VORP + age + position 的薪资回归)
- 工资帽工具:luxury tax / first apron / second apron 影响下的"实际成本"计算
- 交易匹配器:输入交易方案,自动验证 CBA 合规性 + 价值匹配度

## 法律 & 数据来源声明

- 球员统计数据来自公开来源 (basketball-reference, NBA.com)
- 合同数据来自公开来源 (Spotrac, HoopsHype)
- 高阶数据 (EPM/LEBRON/DARKO) 来自各自模型的公开发布
- 本工具用于决策辅助,不构成专业建议
