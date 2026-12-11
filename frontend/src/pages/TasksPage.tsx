import { useEffect, useMemo, useRef, useState } from 'react'
import { Icon } from '../components/Icon'
import { EmptyState, PageHeading, StatusBadge } from '../components/UI'
import { api, requestJson } from '../api/client'
import type { DocumentItem, InvestigateResult, Signal } from '../api/client'
import { errorText, formatDate, listDocuments, listSignals } from '../services/investigations'
import type { InvestigationTask, TaskStatus } from '../types/domain'

export function TasksPage({ tasks, onCreated }: { tasks: InvestigationTask[]; onCreated: (created: InvestigateResult) => void }) {
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState<'all' | TaskStatus>('all')
  const [showForm, setShowForm] = useState(() => window.location.hash.includes('?new=1'))
  const filtered = useMemo(() => tasks.filter(task => `${task.title} ${task.subject} ${task.id}`.toLowerCase().includes(query.toLowerCase()) && (status === 'all' || task.status === status)), [tasks, query, status])
  return <div className="page tasks-page tasks-worklist">
    <PageHeading eyebrow="研判工作 / 调查" title="调查任务" description="信号可自动立项；也可选择已采集的原始文档，直接提出调查问题。" action={<div className="heading-action"><button className="button button-primary" onClick={() => setShowForm(true)}><Icon name="plus" size={17}/>发起调查</button></div>}/>
    <section className="panel task-table-panel"><div className="task-toolbar"><div className="search-box"><Icon name="search" size={19}/><input aria-label="搜索任务" placeholder="搜索项目、机构 / 监测主体或任务 ID" value={query} onChange={event => setQuery(event.target.value)}/></div><div className="select-wrap"><select aria-label="筛选任务状态" value={status} onChange={event => setStatus(event.target.value as 'all' | TaskStatus)}><option value="all">全部状态</option><option value="queued">待领取</option><option value="running">调查中</option><option value="reporting">报告中</option><option value="completed">已完成</option><option value="failed">失败</option><option value="stopped">已停止</option></select></div></div>
    <div className="table-count">显示 <strong>{filtered.length}</strong> / {tasks.length} 条任务</div>
    {filtered.length ? <div className="table-scroll"><table className="task-table"><thead><tr><th>调查项目</th><th>调查状态</th><th>轮次</th><th>证据</th><th>最近更新</th><th aria-label="操作"/></tr></thead><tbody>{filtered.map(task => <tr key={task.id} onClick={() => { window.location.hash = `#/tasks/${task.id}` }}><td data-label="调查项目"><div className="task-name-cell"><span className="task-type-icon"><Icon name="file" size={19}/></span><div><strong>{task.title}</strong><small>{task.subject}</small></div></div></td><td data-label="调查状态"><StatusBadge status={task.status}/></td><td data-label="轮次">{task.currentRound} / {task.totalRounds}</td><td data-label="证据"><span className="evidence-cell">{task.evidenceCount} 条</span></td><td data-label="最近更新" className="muted-cell">{formatDate(task.updatedAt)}</td><td data-label="操作"><a className="table-view" href={`#/tasks/${task.id}`} onClick={event => event.stopPropagation()}>查看详情 <Icon name="arrow" size={15}/></a></td></tr>)}</tbody></table></div> : <EmptyState title={tasks.length ? "没有匹配的任务" : "暂无调查任务"} text={tasks.length ? "试试其他关键词，或从信号列表发起调查。" : "可从待研判信号发起调查，或等待系统自动立项。"} action={<a className="button button-secondary" href="#/signals">查看信号</a>}/>}</section>
    {showForm && <InvestigationModal onClose={() => { setShowForm(false); if (window.location.hash.includes('?new=1')) window.location.hash = '#/tasks' }} onCreated={onCreated}/>}
  </div>
}

function InvestigationModal({ onClose, onCreated }: { onClose: () => void; onCreated: (created: InvestigateResult) => void }) {
  const [signals, setSignals] = useState<Signal[]>([])
  const [documents, setDocuments] = useState<DocumentItem[]>([])
  const [mode, setMode] = useState<'user' | 'signal'>('user')
  const [signalId, setSignalId] = useState('')
  const [documentId, setDocumentId] = useState('')
  const [subject, setSubject] = useState('')
  const [question, setQuestion] = useState('')
  const [followupInstruction, setFollowupInstruction] = useState('')
  const [domain, setDomain] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const pending = useRef<{ fingerprint: string; key: string } | null>(null)
  useEffect(() => { listSignals({ status: 'pending' }).then(items => { const available = items.filter(item => !item.investigation_id); setSignals(available); setSignalId(available[0]?.id || '') }).catch(err => setError(errorText(err))) }, [])
  useEffect(() => { listDocuments().then(items => { setDocuments(items); setDocumentId(items[0]?.id || '') }).catch(err => setError(errorText(err))) }, [])
  useEffect(() => { const onEscape = (event: KeyboardEvent) => { if (event.key === 'Escape') onClose() }; window.addEventListener('keydown', onEscape); return () => window.removeEventListener('keydown', onEscape) }, [onClose])
  const submit = async (event: React.FormEvent) => {
    event.preventDefault(); setSaving(true); setError('')
    try {
      if (mode === 'signal') onCreated(await api.investigateSignal(signalId))
      else {
        if (followupInstruction.trim()) {
          const fingerprint = JSON.stringify({ subject, question, domain, documentId, followupInstruction })
          if (pending.current?.fingerprint !== fingerprint) pending.current = { fingerprint, key: crypto.randomUUID() }
          const task = await requestJson<{ investigation_id: string }>('POST', '/agent-executions/investigate-then-act', {
            body: { subject, question, domain, document_id: documentId,
              instruction: followupInstruction, idempotency_key: pending.current.key },
          })
          pending.current = null
          onCreated({ investigation_id: task.investigation_id, signal_id: '', status: 'created' })
        } else {
          const created = await requestJson<{ id: string }>('POST', '/investigations', {
            body: { subject, question, domain, document_id: documentId },
          })
          onCreated({ investigation_id: created.id, signal_id: '', status: 'created' })
        }
      }
      onClose()
    } catch (err) { setError(errorText(err)) } finally { setSaving(false) }
  }
  const canSubmit = mode === 'signal' ? !!signalId : !!subject.trim() && !!question.trim() && !!documentId
  return <div className="modal-backdrop investigation-modal-backdrop" onMouseDown={event => { if (event.target === event.currentTarget) onClose() }}><div className="modal investigation-modal" role="dialog" aria-modal="true" aria-labelledby="investigate-title"><div className="modal-header"><div><span className="eyebrow">新建调查</span><h2 id="investigate-title">发起调查</h2><p>用户主动调查从已采集原始文档开始；问题本身不是证据。信号调查仍可单独发起。</p></div><button className="icon-button" onClick={onClose} aria-label="关闭"><Icon name="close" size={20}/></button></div><form onSubmit={submit}><div className="form-body">
    <div className="field"><label htmlFor="investigate-mode">发起方式</label><select id="investigate-mode" value={mode} onChange={e => setMode(e.target.value as 'user' | 'signal')}><option value="user">我提出调查问题</option><option value="signal">从商机信号发起</option></select></div>
    {mode === 'signal' ? <div className="field"><label htmlFor="signal-select">商机信号</label><select id="signal-select" value={signalId} onChange={e => setSignalId(e.target.value)}>{signals.map(signal => <option key={signal.id} value={signal.id}>{signal.document.title} · {signal.org?.name}</option>)}</select>{!signals.length && <p>暂无可调查的待研判信号。</p>}</div> : <>
      <div className="field"><label htmlFor="request-subject">调查主体</label><input id="request-subject" maxLength={200} required value={subject} onChange={e => setSubject(e.target.value)}/></div>
      <div className="field"><label htmlFor="request-question">调查问题</label><textarea id="request-question" maxLength={4000} required value={question} onChange={e => setQuestion(e.target.value)}/></div>
      <div className="field"><label htmlFor="request-followup">调查完成后要办的事（可选）</label><textarea id="request-followup" maxLength={8000} value={followupInstruction} onChange={e => setFollowupInstruction(e.target.value)}/><small>报告形成后会等待你指定并授权准确事项；调查期间不执行网页动作。</small></div>
      <div className="field"><label htmlFor="request-domain">领域（可选）</label><input id="request-domain" maxLength={100} value={domain} onChange={e => setDomain(e.target.value)}/></div>
      <div className="field"><label htmlFor="request-document">起始原始文档</label><select id="request-document" required value={documentId} onChange={e => setDocumentId(e.target.value)}>{documents.map(doc => <option key={doc.id} value={doc.id}>{doc.title} · {doc.id}</option>)}</select>{!documents.length && <p>请先在文档库采集原始材料。</p>}</div>
    </>}
    {error && <p className="form-error" role="alert">{error}</p>}</div><div className="modal-actions"><button type="button" className="button button-secondary" onClick={onClose}>取消</button><button className="button button-primary" disabled={!canSubmit || saving}>{saving ? '正在创建…' : '发起调查'}</button></div></form></div></div>
}
