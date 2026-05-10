import { useEffect, useMemo, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ReferenceLine, ResponsiveContainer, Cell
} from 'recharts'

const fmtM = (n) => `$${(n / 1e6).toFixed(1)}M`
const gradeColor = (g) => {
  if (g.startsWith('A+')) return 'bg-[#2d4a3e] text-[#d4f0d8] border-[#2d4a3e]'
  if (g.startsWith('A')) return 'bg-[#2d4a3e] text-[#d4f0d8] border-[#2d4a3e]'
  if (g.startsWith('B+')) return 'bg-[#3a4a3a] text-[#cae0c4] border-[#3a4a3a]'
  if (g.startsWith('B')) return 'bg-[#3a3530] text-[#d4cdb8] border-[#3a3530]'
  if (g.startsWith('C')) return 'bg-[#5a4828] text-[#f0d8a8] border-[#5a4828]'
  if (g.startsWith('D')) return 'bg-[#6a3020] text-[#f0c8b0] border-[#6a3020]'
  return 'bg-[#7a1810] text-[#f4d0c0] border-[#7a1810]'
}

const SAMPLE_PROMPTS = [
  '评估 Wembanyama 续约的合理薪资,需要考虑年龄曲线',
  '我是OKC GM, 该不该给 Hartenstein 提前续约?',
  '比较 Brunson 和 Tatum 哪份合同更值得抄作业',
  'Klay Thompson 现合同性价比如何?',
  '如果用 Brandon Ingram + 一个签换 Brunson, 价值匹配吗?',
]

function App() {
  const [players, setPlayers] = useState([])
  const [selected, setSelected] = useState(null)
  const [valuation, setValuation] = useState(null)
  const [loading, setLoading] = useState(false)
  const [search, setSearch] = useState('')
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      content: '欢迎来到 **The Front Office** —— GM 薪资评估桌。\n\n我可以帮你做四件事:\n\n- 评估单个球员的合理薪资区间\n- 判断现有合同的性价比 (A+ 到 F)\n- 对比多个球员做交易/续约决策\n- 给出具体合同年限和条款建议\n\n左边可以快速选球员看估值卡片;或者直接在这里问我。'
    }
  ])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const chatRef = useRef(null)

  // 加载球员名单
  useEffect(() => {
    fetch('/api/players')
      .then(r => r.json())
      .then(setPlayers)
      .catch(e => console.error('Failed to load players', e))
  }, [])

  // 选中球员 → 拉估值
  useEffect(() => {
    if (!selected) return
    setLoading(true)
    setValuation(null)
    fetch(`/api/evaluate/${selected}`)
      .then(r => r.json())
      .then(d => { setValuation(d); setLoading(false) })
      .catch(() => setLoading(false))
  }, [selected])

  // 聊天滚动到底
  useEffect(() => {
    if (chatRef.current) {
      chatRef.current.scrollTop = chatRef.current.scrollHeight
    }
  }, [messages, busy])

  const filtered = useMemo(() => {
    if (!search) return players
    const q = search.toLowerCase()
    return players.filter(p =>
      p.name.toLowerCase().includes(q) ||
      p.team.toLowerCase().includes(q) ||
      p.position.toLowerCase().includes(q)
    )
  }, [players, search])

  const sendMessage = async (text) => {
    if (!text.trim() || busy) return
    const userMsg = { role: 'user', content: text }
    const newMsgs = [...messages, userMsg]
    setMessages(newMsgs)
    setInput('')
    setBusy(true)
    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ messages: newMsgs })
      })
      const data = await res.json()
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: data.reply,
        toolCalls: data.tool_calls
      }])
    } catch (e) {
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: '⚠️ 连接错误。请确保后端在 :8000 运行。'
      }])
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="h-screen w-screen flex flex-col bg-ink text-paper relative" style={{zIndex: 2}}>
      {/* 顶部刊头 */}
      <header className="flex items-end justify-between px-8 py-4 border-b border-rule">
        <div className="flex items-baseline gap-6">
          <div>
            <div className="smallcaps text-gold">VOL. 1 · MVP EDITION · {new Date().toLocaleDateString('en-US', {month:'long', day:'numeric', year:'numeric'})}</div>
            <h1 className="font-display text-3xl font-black tracking-tight leading-none mt-1">
              The Front Office
            </h1>
            <div className="font-display italic text-sm text-paper-warm mt-0.5">
              A GM's Salary Desk · 四象限球员估值
            </div>
          </div>
        </div>
        <div className="text-right">
          <div className="smallcaps text-gold">DATABASE</div>
          <div className="font-mono text-sm tnum">{players.length} PLAYERS · 2024-25</div>
          <div className="text-xs text-paper-warm/60 mt-0.5">snapshot · cap $140.6M</div>
        </div>
      </header>

      {/* 三栏主体 */}
      <main className="flex-1 grid grid-cols-[280px_1fr_440px] overflow-hidden">

        {/* 左:球员索引 */}
        <aside className="border-r border-rule overflow-y-auto">
          <div className="sticky top-0 bg-ink border-b border-rule p-4 z-10">
            <div className="smallcaps text-gold mb-2">PLAYER INDEX</div>
            <input
              type="text"
              placeholder="搜索球员/球队…"
              value={search}
              onChange={e => setSearch(e.target.value)}
              className="w-full bg-transparent border-b border-rule text-paper text-sm py-1.5 px-1 focus:outline-none focus:border-accent transition-colors placeholder:text-paper/30"
            />
          </div>
          <ul className="divide-y divide-rule/50">
            {filtered.map(p => (
              <li key={p.id}>
                <button
                  onClick={() => setSelected(p.id)}
                  className={`w-full text-left px-4 py-2.5 hover:bg-rule/30 transition-colors ${selected === p.id ? 'bg-rule/50 border-l-2 border-accent' : 'border-l-2 border-transparent'}`}
                >
                  <div className="flex items-baseline justify-between">
                    <span className="font-display font-medium text-paper">{p.name}</span>
                    <span className="font-mono text-[10px] text-paper-warm/60 tnum">{p.team}</span>
                  </div>
                  <div className="flex items-baseline justify-between mt-0.5">
                    <span className="text-[11px] text-paper-warm/60">{p.position} · {p.age}</span>
                    <span className="font-mono text-[11px] text-gold tnum">{fmtM(p.current_aav)}</span>
                  </div>
                </button>
              </li>
            ))}
          </ul>
        </aside>

        {/* 中:聊天 */}
        <section className="flex flex-col overflow-hidden">
          <div ref={chatRef} className="flex-1 overflow-y-auto px-8 py-6 space-y-6">
            {messages.map((m, i) => (
              <ChatBubble key={i} msg={m} onPlayerClick={setSelected} />
            ))}
            {busy && (
              <div className="flex items-center gap-2 text-paper-warm/60 text-sm pl-1">
                <span className="dot-1 w-1.5 h-1.5 rounded-full bg-accent inline-block" />
                <span className="dot-2 w-1.5 h-1.5 rounded-full bg-accent inline-block" />
                <span className="dot-3 w-1.5 h-1.5 rounded-full bg-accent inline-block" />
                <span className="ml-2 italic font-display">consulting the war room…</span>
              </div>
            )}

            {messages.length === 1 && (
              <div className="mt-8">
                <div className="smallcaps text-gold mb-3">SUGGESTED QUERIES</div>
                <div className="grid gap-2">
                  {SAMPLE_PROMPTS.map((p, i) => (
                    <button
                      key={i}
                      onClick={() => sendMessage(p)}
                      className="text-left px-4 py-2.5 border border-rule hover:border-accent hover:bg-rule/20 transition-all text-sm text-paper-warm group"
                    >
                      <span className="text-accent mr-2 font-display">→</span>
                      {p}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* 输入框 */}
          <div className="border-t border-rule p-4">
            <div className="flex items-end gap-3 bg-rule/20 border border-rule focus-within:border-accent transition-colors">
              <span className="font-mono text-accent text-lg pl-4 pb-2">›</span>
              <textarea
                value={input}
                onChange={e => setInput(e.target.value)}
                onKeyDown={e => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault()
                    sendMessage(input)
                  }
                }}
                placeholder="问关于薪资、合同、交易的问题…"
                rows={1}
                className="flex-1 bg-transparent py-3 text-paper text-sm focus:outline-none resize-none placeholder:text-paper/30"
                style={{minHeight: '24px', maxHeight: '120px'}}
              />
              <button
                onClick={() => sendMessage(input)}
                disabled={busy || !input.trim()}
                className="px-4 py-2 mr-2 mb-2 bg-accent text-paper text-xs smallcaps disabled:opacity-30 hover:bg-accent/80 transition-colors"
              >
                Send ↵
              </button>
            </div>
            <div className="text-[10px] text-paper-warm/40 mt-2 px-1 font-mono">
              ENTER 发送 · SHIFT+ENTER 换行 · Agent 会调用估值工具并展示推理
            </div>
          </div>
        </section>

        {/* 右:估值仪表盘 */}
        <aside className="border-l border-rule overflow-y-auto bg-rule/10">
          {!selected && (
            <div className="h-full flex flex-col items-center justify-center p-8 text-center">
              <div className="font-display text-6xl text-rule mb-3">∅</div>
              <div className="smallcaps text-gold mb-2">VALUATION DESK</div>
              <p className="text-paper-warm/50 text-sm font-display italic max-w-[260px]">
                从左侧选择一名球员,展开四象限薪资估值与合同性价比报告。
              </p>
            </div>
          )}
          {selected && loading && (
            <div className="p-8 text-center text-paper-warm/60 font-display italic">
              汇编中…
            </div>
          )}
          {selected && !loading && valuation && (
            <ValuationCard data={valuation} />
          )}
        </aside>
      </main>
    </div>
  )
}

function ChatBubble({ msg, onPlayerClick }) {
  const isUser = msg.role === 'user'
  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div className={`max-w-[85%] ${isUser ? 'order-2' : 'order-1'}`}>
        <div className="smallcaps mb-1 text-paper-warm/40">
          {isUser ? 'GM' : 'CONSULTANT'}
        </div>
        <div className={`px-5 py-3.5 ${
          isUser
            ? 'bg-accent/15 border-l-2 border-accent text-paper'
            : 'bg-rule/20 border-l-2 border-gold text-paper'
        }`}>
          {/* tool calls 标签 */}
          {msg.toolCalls && msg.toolCalls.length > 0 && (
            <div className="mb-3 pb-3 border-b border-rule/50 space-y-1">
              {msg.toolCalls.map((tc, i) => (
                <div key={i} className="text-[10px] font-mono text-gold/80 flex items-center gap-2">
                  <span className="px-1.5 py-0.5 bg-gold/10 border border-gold/30">TOOL</span>
                  <span>{tc.name}</span>
                  <span className="text-paper-warm/40">→</span>
                  <span className="text-paper-warm/60 truncate">
                    {JSON.stringify(tc.input)}
                  </span>
                </div>
              ))}
            </div>
          )}
          <div className="prose-gm text-sm">
            <ReactMarkdown>{msg.content}</ReactMarkdown>
          </div>
        </div>
      </div>
    </div>
  )
}

function ValuationCard({ data }) {
  const { player, methods, consensus, cap_context, notes } = data

  // 准备图表数据
  const chartData = methods.map(m => ({
    name: m.method.replace(' Production', '').replace(' Comp', '').replace(' Projection', '').replace(' Adjusted', ''),
    low: m.low / 1e6,
    mid: m.mid / 1e6,
    high: m.high / 1e6,
    range: (m.high - m.low) / 1e6,
  }))

  return (
    <div className="p-6 space-y-5">
      {/* 球员标题 */}
      <div className="rule-double pb-3">
        <div className="smallcaps text-accent">SUBJECT</div>
        <h2 className="font-display text-3xl font-black tracking-tight mt-1 leading-none">
          {player.name}
        </h2>
        <div className="flex items-baseline gap-3 mt-2 text-xs font-mono tnum text-paper-warm/70">
          <span className="text-gold font-bold">{player.team}</span>
          <span>·</span>
          <span>{player.position}</span>
          <span>·</span>
          <span>AGE {player.age}</span>
          <span>·</span>
          <span>EXP {player.years_exp}Y</span>
        </div>
        <div className="mt-2 text-[11px] italic text-paper-warm/60 font-display">
          {player.role_archetype.replace(/_/g, ' ')}
        </div>
      </div>

      {/* 共识区间 + 合同性价比 */}
      <div>
        <div className="smallcaps text-gold mb-2">CONSENSUS RANGE</div>
        <div className="flex items-baseline gap-2 font-mono tnum">
          <span className="text-paper-warm/60 text-sm">{fmtM(consensus.low)}</span>
          <span className="text-paper-warm/40">—</span>
          <span className="text-3xl font-display font-black text-accent">
            {fmtM(consensus.mid)}
          </span>
          <span className="text-paper-warm/40">—</span>
          <span className="text-paper-warm/60 text-sm">{fmtM(consensus.high)}</span>
        </div>
        <div className="text-[10px] text-paper-warm/50 mt-1 font-mono">PER YEAR · ANNUAL AVG VALUE</div>
      </div>

      {/* 合同性价比卡片 */}
      <div className="grid grid-cols-2 gap-3">
        <div className="border border-rule p-3">
          <div className="smallcaps text-paper-warm/50 mb-1">CURRENT AAV</div>
          <div className="font-mono text-xl tnum text-paper">{fmtM(cap_context.current_aav)}</div>
        </div>
        <div className={`border p-3 ${gradeColor(cap_context.contract_grade)}`}>
          <div className="smallcaps opacity-70 mb-1">CONTRACT GRADE</div>
          <div className="font-display text-lg font-black leading-tight">
            {cap_context.contract_grade}
          </div>
        </div>
      </div>

      {/* 盈亏 */}
      <div className="border-l-2 border-accent pl-3 py-1">
        <div className="text-[10px] smallcaps text-paper-warm/50">SURPLUS / (DEFICIT)</div>
        <div className={`font-mono text-xl tnum font-bold ${cap_context.surplus_value >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
          {cap_context.surplus_value >= 0 ? '+' : '−'}{fmtM(Math.abs(cap_context.surplus_value))}/年
        </div>
      </div>

      {/* 方法对比图 */}
      <div>
        <div className="smallcaps text-gold mb-2">METHODS BREAKDOWN</div>
        <div className="bg-ink border border-rule p-3">
          <ResponsiveContainer width="100%" height={180}>
            <BarChart data={chartData} margin={{ top: 5, right: 10, left: -10, bottom: 5 }}>
              <CartesianGrid strokeDasharray="2 2" stroke="#3a3530" />
              <XAxis dataKey="name" tick={{ fill: '#b8945c', fontSize: 9, fontFamily: 'JetBrains Mono' }} />
              <YAxis tick={{ fill: '#b8945c', fontSize: 9, fontFamily: 'JetBrains Mono' }} unit="M"/>
              <Tooltip
                contentStyle={{ background: '#0a0908', border: '1px solid #c14820', fontSize: 12, fontFamily: 'JetBrains Mono' }}
                labelStyle={{ color: '#c14820' }}
                formatter={(v, n) => [`$${v.toFixed(1)}M`, n.toUpperCase()]}
              />
              <ReferenceLine y={cap_context.current_aav / 1e6} stroke="#f4f1ea" strokeDasharray="3 3" label={{ value: 'CURRENT', fill: '#f4f1ea', fontSize: 9, position: 'right' }}/>
              <Bar dataKey="low" fill="#3a3530" />
              <Bar dataKey="mid" fill="#c14820" />
              <Bar dataKey="high" fill="#b8945c" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* 各方法详情 */}
      <div className="space-y-2">
        {methods.map((m, i) => (
          <div key={i} className="border-l border-rule pl-3 py-1">
            <div className="flex items-baseline justify-between">
              <span className="smallcaps text-gold">{m.method}</span>
              <span className="font-mono text-xs tnum text-accent">
                {fmtM(m.mid)}
              </span>
            </div>
            <p className="text-[11px] text-paper-warm/70 mt-1 leading-relaxed">{m.reasoning}</p>
          </div>
        ))}
      </div>

      {/* 警示 */}
      {notes.length > 0 && (
        <div className="border-t border-rule pt-3 space-y-1.5">
          <div className="smallcaps text-gold mb-2">ANALYST NOTES</div>
          {notes.map((n, i) => (
            <div key={i} className="text-[11px] text-paper-warm leading-relaxed">{n}</div>
          ))}
        </div>
      )}

      {/* 关键统计 */}
      <details className="border-t border-rule pt-3">
        <summary className="smallcaps text-gold cursor-pointer hover:text-accent transition-colors">
          KEY STATS · CLICK TO EXPAND
        </summary>
        <div className="mt-3 grid grid-cols-3 gap-2 font-mono text-[11px] tnum">
          <Stat label="PPG" v={player.stats.ppg} />
          <Stat label="RPG" v={player.stats.rpg} />
          <Stat label="APG" v={player.stats.apg} />
          <Stat label="TS%" v={(player.stats.ts_pct * 100).toFixed(1) + '%'} />
          <Stat label="USG%" v={player.stats.usg_pct + '%'} />
          <Stat label="GP" v={player.stats.gp} />
          <Stat label="VORP" v={player.advanced.vorp} hl />
          <Stat label="BPM" v={player.advanced.bpm} hl />
          <Stat label="WS" v={player.advanced.win_shares} hl />
          <Stat label="EPM" v={player.advanced.epm} hl />
          <Stat label="LEBRON" v={player.advanced.lebron} hl />
          <Stat label="DARKO" v={player.advanced.darko_dpm} hl />
        </div>
      </details>

      {/* CAP 上下文 */}
      <div className="border-t border-rule pt-3 space-y-1 font-mono text-[10px] tnum text-paper-warm/60">
        <div className="flex justify-between"><span>STD MAX (this player)</span><span>{fmtM(cap_context.standard_max)}</span></div>
        <div className="flex justify-between"><span>SUPERMAX</span><span>{fmtM(cap_context.supermax)}</span></div>
        <div className="flex justify-between"><span>CONTRACT TYPE</span><span className="text-gold">{player.contract.type}</span></div>
        <div className="flex justify-between"><span>YEARS REMAINING</span><span>{player.contract.years_remaining}</span></div>
      </div>
    </div>
  )
}

function Stat({ label, v, hl }) {
  return (
    <div className="flex flex-col">
      <span className="text-[9px] smallcaps text-paper-warm/40">{label}</span>
      <span className={hl ? 'text-gold font-bold' : 'text-paper'}>{v}</span>
    </div>
  )
}

export default App
