import { useEffect, useRef, useState } from 'react'
import { requestJson } from '../api/client'
import type { User } from '../api/client'
import { PageHeading } from '../components/UI'
import { errorText } from '../services/investigations'
import '../components/execution/execution.css'

interface WorkItem {
  id: string
  created_by?: string
  assignee_id: string
  assignee_name?: string
  title: string
  body?: string
  completion_criteria?: string
  status: 'open' | 'in_progress' | 'submitted' | 'completed'
  investigation_id: string | null
  report_id: string | null
  report_investigation_id?: string | null
  evidence_ids_json?: string
  execution_id: string | null
  created_at: string
}
interface Response { id: string; author_id: string; body: string; created_at: string }
interface Assignee { id: string; name: string }
interface ExecutionGrant { action: string; title: string; body: string; completion_criteria: string; assignee_id: string; investigation_id: string; report_id: string; evidence_ids: string[] }
interface ExecutionTask { id: string; status: string; authorization_json: string }
const labels: Record<WorkItem['status'], string> = { open: '待接手', in_progress: '处理中', submitted: '已提交', completed: '已完成' }
const get = <T,>(path: string) => requestJson<T>('GET', `/work-items${path}`)
const post = <T,>(path: string, body: unknown = {}) => requestJson<T>('POST', `/work-items${path}`, { body })

export function WorkItemsPage({ user, id }: { user: User; id?: string }) {
  const [items, setItems] = useState<WorkItem[]>([])
  const [item, setItem] = useState<WorkItem | null>(null)
  const [responses, setResponses] = useState<Response[]>([])
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [criteria, setCriteria] = useState('')
  const [assignee, setAssignee] = useState(user.id)
  const [assignees, setAssignees] = useState<Assignee[]>([])
  const [investigation, setInvestigation] = useState('')
  const [report, setReport] = useState('')
  const [evidence, setEvidence] = useState('')
  const [reply, setReply] = useState('')
  const [executionId, setExecutionId] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const pending = useRef<{ key: string; fingerprint: string } | null>(null)
  const load = () => id
    ? Promise.all([get<WorkItem>(`/${encodeURIComponent(id)}`), get<Response[]>(`/${encodeURIComponent(id)}/responses`)]).then(([detail, history]) => { setItem(detail); setResponses(history) })
    : get<WorkItem[]>('').then(setItems)
  useEffect(() => { setError(''); void load().catch(err => setError(errorText(err))) }, [id])
  useEffect(() => { void requestJson<Assignee[]>('GET', '/users/assignees').then(setAssignees).catch(err => setError(errorText(err))) }, [])
  useEffect(() => {
    if (id) return
    const execution = new URLSearchParams(window.location.search).get('execution')
    if (!execution) return
    void requestJson<ExecutionTask>('GET', `/agent-executions/${encodeURIComponent(execution)}`).then(task => {
      if (task.status !== 'running') throw new Error('关联执行任务尚未开始')
      const grant = JSON.parse(task.authorization_json) as ExecutionGrant
      if (grant.action !== 'create_follow_up_work_item') throw new Error('执行任务未授权创建核查事项')
      setExecutionId(task.id); setTitle(grant.title); setBody(grant.body)
      setCriteria(grant.completion_criteria); setAssignee(grant.assignee_id)
      setInvestigation(grant.investigation_id); setReport(grant.report_id)
      setEvidence(grant.evidence_ids.join(', '))
    }).catch(err => setError(errorText(err)))
  }, [id])
  const create = async (event: React.FormEvent) => {
    event.preventDefault(); setBusy(true); setError('')
    const payload = {
      title, body, completion_criteria: criteria, assignee_id: assignee,
      investigation_id: investigation.trim() || null, report_id: report.trim() || null,
      evidence_ids: evidence.split(/[\s,，]+/).map(ref => ref.trim()).filter(Boolean),
      execution_id: executionId,
    }
    const fingerprint = JSON.stringify(payload)
    if (pending.current?.fingerprint !== fingerprint) pending.current = { key: crypto.randomUUID(), fingerprint }
    try {
      const created = await post<WorkItem>('', { ...payload, idempotency_key: pending.current!.key })
      pending.current = null
      window.location.hash = `#/work-items/${created.id}`
    } catch (err) { setError(errorText(err)) } finally { setBusy(false) }
  }
  const action = async (kind: 'start' | 'complete' | 'responses') => {
    if (!id) return
    setBusy(true); setError('')
    try { await post(`/${encodeURIComponent(id)}/${kind}`, kind === 'responses' ? { body: reply } : {})
      setReply(''); await load()
    } catch (err) { setError(errorText(err)) } finally { setBusy(false) }
  }
  const refs: string[] = item?.evidence_ids_json ? JSON.parse(item.evidence_ids_json) : []
  const reportInvestigationId = item?.report_investigation_id || item?.investigation_id
  const assigneeName = item && (item.assignee_name || assignees.find(person => person.id === item.assignee_id)?.name || '负责人信息待加载')
  return <div className="page tasks-page">
    <PageHeading eyebrow="研判工作 / 业务事项" title={item ? item.title : '业务事项'}
      description="保存调查后的行动任务，负责人可接手并答复；执行任务状态与事项处理状态分别记录。"
      action={item ? <a className="button button-secondary" href="#/work-items">返回事项列表</a> : undefined}/>
    {error && <p className="form-error" role="alert">{error}</p>}
    {id ? item && <section className="panel work-detail" data-work-item-id={item.id}>
      <div className="work-detail-heading"><p>创建于 {new Date(item.created_at).toLocaleString('zh-CN')}</p><span className={`execution-badge state-${item.status}`}><strong>状态：</strong>{labels[item.status]}</span></div>
      <div className="work-owner"><span className="work-avatar" aria-hidden="true">{assigneeName?.slice(0, 1)}</span><p><strong>负责人：</strong>{assigneeName}</p></div>
      <div className="work-content"><h2>待办内容</h2><p>{item.body}</p></div><div className="work-criteria"><h2>完成条件</h2><p>{item.completion_criteria}</p></div>
      <div className="work-related"><h2>关联调查与依据</h2>
      <p><strong>调查：</strong>{item.investigation_id
        ? <a href={`#/tasks/${item.investigation_id}`}>查看调查过程 →</a>
        : '未关联'}</p>
      <p><strong>报告：</strong>{item.report_id && reportInvestigationId
        ? <a href={`#/reports/${reportInvestigationId}`}>查看完整报告与任务核验 →</a>
        : '未关联'}</p>
      <p><strong>证据：</strong>{refs.length ? `已关联 ${refs.length} 条调查证据，可在报告中查看` : '请查看关联报告和事项正文中的依据'}　{item.execution_id && <span>由个人 Agent 任务生成</span>}</p>
      <details><summary>记录标识（用于问题排查）</summary><p>事项编号：{item.id}<br/>执行任务：{item.execution_id || '无'}</p></details>
      </div>
      {item.assignee_id === user.id && item.status === 'open' && <button className="button button-secondary" disabled={busy} onClick={() => action('start')}>接手事项</button>}
      {item.assignee_id === user.id && ['open', 'in_progress'].includes(item.status) && <div className="field"><label htmlFor="work-item-reply">处理答复</label><textarea id="work-item-reply" value={reply} onChange={event => setReply(event.target.value)}/><button className="button button-primary" disabled={busy || !reply.trim()} onClick={() => action('responses')}>提交答复</button></div>}
      {item.created_by === user.id && item.status === 'submitted' && <button className="button button-primary" disabled={busy} onClick={() => action('complete')}>验收完成</button>}
      <h2>答复记录</h2>{responses.length ? responses.map(response => <article key={response.id}><small>{assignees.find(person=>person.id===response.author_id)?.name || '事项参与人'} · {new Date(response.created_at).toLocaleString()}</small><p>{response.body}</p></article>) : <p>暂无答复</p>}
    </section> : <>
      {user.role !== 'viewer' && <section className="panel" style={{ padding: 24 }}><h2>创建事项</h2><form onSubmit={create}>
        <div className="field"><label htmlFor="work-item-title">标题</label><input id="work-item-title" required maxLength={200} value={title} onChange={event => setTitle(event.target.value)}/></div>
        <div className="field"><label htmlFor="work-item-body">正文</label><textarea id="work-item-body" required maxLength={16000} value={body} onChange={event => setBody(event.target.value)}/></div>
        <div className="field"><label htmlFor="work-item-criteria">完成条件</label><textarea id="work-item-criteria" required maxLength={4000} value={criteria} onChange={event => setCriteria(event.target.value)}/></div>
        <div className="field"><label htmlFor="work-item-assignee">负责人</label><select id="work-item-assignee" required value={assignee} onChange={event => setAssignee(event.target.value)}>{assignees.map(person => <option key={person.id} value={person.id}>{person.name}</option>)}</select></div>
        {!executionId && <details className="work-advanced"><summary>高级关联设置（可选）</summary><p>从报告页交给 Agent 办理时，系统会自动绑定调查与报告。</p><div className="field"><label htmlFor="work-item-investigation">关联调查 ID（可选）</label><input id="work-item-investigation" value={investigation} onChange={event => setInvestigation(event.target.value)}/></div>
        <div className="field"><label htmlFor="work-item-report">关联报告 ID（可选）</label><input id="work-item-report" value={report} onChange={event => setReport(event.target.value)}/></div>
        <div className="field"><label htmlFor="work-item-evidence">证据 ID（可选，逗号分隔；需属于关联调查）</label><input id="work-item-evidence" value={evidence} onChange={event => setEvidence(event.target.value)}/></div></details>}
        <button className="button button-primary" disabled={busy || !title.trim() || !body.trim() || !criteria.trim() || !assignee.trim()}>{busy ? '保存中…' : '保存事项'}</button>
      </form>{executionId && <p>已按你确认的草稿准备内容，并自动绑定调查与报告。本次只保存已授权内容。</p>}</section>}
      <section className="panel" style={{ padding: 24 }}><h2>已有事项</h2>{items.length ? items.map(row => <p key={row.id}><a href={`#/work-items/${row.id}`}>{row.title}</a> · {labels[row.status]}</p>) : <p>暂无事项</p>}</section>
    </>}
  </div>
}
