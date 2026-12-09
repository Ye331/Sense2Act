import { useCallback, useEffect, useRef, useState } from 'react'
import { requestJson } from '../../api/client'
import { TrustPanel } from './TrustPanel'
import { ExecutionHistory } from './ExecutionHistory'
import { MediaReviewPanel } from './MediaReviewPanel'
import { AgentPlanPanel } from './AgentPlanPanel'
import './execution.css'

interface Intent { id: string; instruction: string; status: string; last_error: string | null; context_json?: string; created_at?: string }
interface Assignee { id: string; name: string }
interface Artifact { id: string; business_record_id: string; display_name: string }
const labels: Record<string, string> = { waiting_investigation: '等待调查', waiting_user: '规划与待确认', queued: '排队中', running: '执行中', verifying: '回读核验中', cancelled: '已取消', failed: '未完成', succeeded: '已完成' }
async function request<T>(path: string, body?: unknown): Promise<T> {
  return requestJson<T>(body === undefined ? 'GET' : 'POST', `/agent-executions${path}`, { body })
}

export function ExecutionPanel({ reportId }: { reportId: string }) {
  const [instruction, setInstruction] = useState('')
  const [items, setItems] = useState<Intent[]>([])
  const [filter, setFilter] = useState<'all' | 'succeeded' | 'waiting_user'>('all')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [grantFor, setGrantFor] = useState<string | null>(null)
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [criteria, setCriteria] = useState('')
  const [assignee, setAssignee] = useState('')
  const [assignees, setAssignees] = useState<Assignee[]>([])
  const [managed, setManaged] = useState<Record<string,boolean>>({})
  const [allowFollowup, setAllowFollowup] = useState(false)
  const onManaged = useCallback((id:string,value:boolean)=>setManaged(old=>old[id]===value?old:{...old,[id]:value}),[])
  const [artifacts, setArtifacts] = useState<Record<string, Artifact[]>>({})
  const pending = useRef<{ instruction: string; key: string } | null>(null)
  useEffect(() => { void requestJson<Assignee[]>('GET', '/users/assignees').then(rows => {
    setAssignees(rows); setAssignee(current => current || rows[0]?.id || '')
  }).catch(e => setError((e as Error).message)) }, [])
  useEffect(() => {
    let active = true
    const load = () => request<Intent[]>(`?report_id=${encodeURIComponent(reportId)}`)
      .then(rows => {
        if (!active) return
        setItems(rows)
        void Promise.all(rows.filter(row => row.status === 'succeeded').map(async row => {
          const found = await request<Artifact[]>(`/${row.id}/artifacts`)
          if (active) setArtifacts(current => ({ ...current, [row.id]: found }))
        })).catch(e => { if (active) setError((e as Error).message) })
      }).catch(e => { if (active) setError(e.message) })
    void load()
    const timer = setInterval(load, 5000)
    return () => { active = false; clearInterval(timer) }
  }, [reportId])
  async function submit() {
    setBusy(true); setError('')
    if (pending.current?.instruction !== instruction) pending.current = { instruction, key: crypto.randomUUID() }
    try {
      const created = await request<Intent>('', { report_id: reportId, instruction, idempotency_key: pending.current!.key })
      await request(`/${created.id}/plan`, { allow_followup: allowFollowup })
      pending.current = null; setInstruction(''); setFilter('waiting_user')
      setItems(await request<Intent[]>(`?report_id=${encodeURIComponent(reportId)}`))
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  async function cancel(id: string) {
    try {
      const item = await request<Intent>(`/${id}/cancel`, {})
      setItems(rows => rows.map(row => row.id === id ? item : row))
    } catch (e) { setError((e as Error).message) }
  }
  async function recover(id: string) {
    setError('')
    try { await request(`/${id}/recover-interrupted`,{});setItems(await request<Intent[]>(`?report_id=${encodeURIComponent(reportId)}`)) }
    catch(e) { setError((e as Error).message) }
  }
  async function authorize(id: string) {
    setBusy(true); setError('')
    try {
      const item = await request<Intent>(`/${id}/authorize-work-item`, {
        title, body, completion_criteria: criteria, assignee_id: assignee, evidence_ids: [],
      })
      setItems(rows => rows.map(row => row.id === id ? item : row))
      setGrantFor(null); setTitle(''); setBody(''); setCriteria(''); setFilter('all')
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  return <><TrustPanel reportId={reportId}/><section className="panel report-section execution-panel">
    <div className="panel-heading"><h2>交给我的 Agent</h2></div>
    <p>描述目标，Agent 将读取本报告的依据、核验行动前提并起草事项。你确认当前版本后，再执行云端保存与独立回读。</p>
    <label className="field"><span>希望 Agent 完成什么</span><textarea value={instruction} maxLength={8000} onChange={e => setInstruction(e.target.value)} placeholder="例如：依据发布材料安排接入评测，条件不足时提出补核事项，提交前让我确认。" /></label>
    <label className="plan-entry"><input type="checkbox" checked={allowFollowup} onChange={e=>setAllowFollowup(e.target.checked)}/>允许针对材料缺口自动补查一次</label>
    <button className="button button-primary" disabled={busy || !instruction.trim()} onClick={submit}>交给 Agent 规划</button>
    {error && <p role="alert">{error}</p>}
    <div className="execution-overview" aria-label="筛选执行任务">{([['all', '全部任务'], ['succeeded', '已完成'], ['waiting_user', '规划与待确认']] as const).map(([value, label]) => <button key={value} type="button" aria-pressed={filter === value} onClick={() => setFilter(value)}>{label} <b>{value === 'all' ? items.length : items.filter(item => item.status === value).length}</b></button>)}</div>
    {!items.length && <p className="execution-empty">还没有执行任务。写下希望办理的事项，保存后确认本次授权内容。</p>}
    {items.length > 0 && !items.some(item => filter === 'all' || item.status === filter) && <p className="execution-empty">当前没有{filter === 'succeeded' ? '已完成' : '待授权'}的任务。</p>}
    {items.filter(item => filter === 'all' || item.status === filter).map(item => <article key={item.id} className="execution-card" data-task-id={item.id}>
      <div className="execution-card-heading"><strong className={`execution-badge state-${item.status}`}>{labels[item.status] || '状态待确认'}</strong><small className="execution-reference">{item.created_at ? new Date(item.created_at).toLocaleString('zh-CN') : '我的任务'}</small></div><p className="execution-instruction">{item.instruction}</p>
      {item.last_error && <details className="execution-history"><summary>查看上次未完成的原因</summary><p>{item.last_error}</p></details>}
      {artifacts[item.id]?.map(artifact => <div className="execution-artifact" key={artifact.id}><span>已验证产物 · 已保存并回读</span><a href={`#/work-items/${artifact.business_record_id}`}>{artifact.display_name} →</a><small>查看事项内容、负责人及后续办理进度</small></div>)}
      <ExecutionHistory taskId={item.id} status={item.status}/>
      <AgentPlanPanel taskId={item.id} taskStatus={item.status} assignees={assignees} onManaged={onManaged}/>
      {item.status==='running'&&<details className="execution-history"><summary>执行长时间没有变化？</summary><p>只有执行器失联且任务超过十分钟未更新，才能转入待复核。先查看关联事项，恢复不会重新执行网页操作。</p><button className="button" onClick={()=>recover(item.id)}>检查并恢复中断任务</button></details>}
      {item.status === 'waiting_user' && managed[item.id]===false && <button className="button" onClick={() => setGrantFor(item.id)}>手工指定核查事项并授权</button>}
      {grantFor === item.id && managed[item.id]===false && <div className="panel" style={{ padding: 16 }}>
        <p>本次仅授权创建一条后续核查事项。报告中的未核内容仍需在事项中明确为待核。</p>
        <label className="field"><span>事项标题</span><input value={title} maxLength={200} onChange={e => setTitle(e.target.value)} /></label>
        <label className="field"><span>事项正文</span><textarea value={body} maxLength={16000} onChange={e => setBody(e.target.value)} /></label>
        <label className="field"><span>完成条件</span><textarea value={criteria} maxLength={4000} onChange={e => setCriteria(e.target.value)} /></label>
        <label className="field"><span>负责人</span><select value={assignee} onChange={e => setAssignee(e.target.value)}>{assignees.map(person => <option key={person.id} value={person.id}>{person.name}</option>)}</select></label>
        <button className="button button-primary" disabled={busy || !title.trim() || !body.trim() || !criteria.trim() || !assignee} onClick={() => authorize(item.id)}>授权并排队</button>
        <button className="button" onClick={() => setGrantFor(null)}>收起</button>
      </div>}
      {['waiting_user', 'queued', 'waiting_investigation'].includes(item.status) && <button className="button" onClick={() => cancel(item.id)}>取消任务</button>}
    </article>)}
  </section><MediaReviewPanel reportId={reportId}/></>
}
