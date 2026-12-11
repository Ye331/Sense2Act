import { useCallback, useEffect, useRef, useState } from 'react'
import { requestJson } from '../../api/client'
import { TrustPanel } from './TrustPanel'
import { BaseSelect } from '../BaseSelect'
import { ExecutionHistory } from './ExecutionHistory'
import { MediaReviewPanel } from './MediaReviewPanel'
import { AgentPlanPanel } from './AgentPlanPanel'
import './execution.css'
import { TaskMessages } from './TaskMessages'
import type { Message } from './TaskMessages'
import { downloadBusinessDocument } from './downloadBusinessDocument'
import { FeishuTaskAction } from './FeishuTaskAction'
import { TaskIntakePanel } from './TaskIntakePanel'

interface Intent { id: string; instruction: string; status: string; last_error: string | null; context_json?: string; created_at?: string }
interface Assignee { id: string; name: string }
interface Artifact { artifact_type: string; document_id?: string; id: string; business_record_id: string; display_name: string }
interface ConversationState { active_execution_id:string; active_status:string; document_id?:string; current_version?:number }
const labels: Record<string, string> = { waiting_investigation: '等待调查', waiting_user: '规划与待确认', queued: '排队中', running: '执行中', verifying: '回读核验中', cancelled: '已取消', failed: '未完成', succeeded: '已完成' }
async function request<T>(path: string, body?: unknown): Promise<T> {
  return requestJson<T>(body === undefined ? 'GET' : 'POST', `/agent-executions${path}`, { body })
}

export function ExecutionPanel({ reportId, userName, standalone = false }: { reportId: string; userName: string; standalone?: boolean }) {
  const [planningAvailable,setPlanningAvailable] = useState<boolean | null>(null)
  const [executionAvailable,setExecutionAvailable] = useState(false)
  const [localDocumentOnly,setLocalDocumentOnly] = useState(false)
  const [selected, setSelected] = useState(() => window.location.hash.split('?')[0].split('/')[2] || '')
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(0)
  const [messageRevision, setMessageRevision] = useState(0)
  const [taskViews,setTaskViews] = useState<Record<string,'content'|'chat'>>({})
  const [messageLog,setMessageLog] = useState<{taskId:string;messages:Message[]}|null>(null)
  useEffect(() => { const change = () => setSelected(window.location.hash.split('?')[0].split('/')[2] || ''); window.addEventListener('hashchange', change); return () => window.removeEventListener('hashchange', change) }, [])
  const [instruction, setInstruction] = useState('')
  const [intakeId,setIntakeId] = useState('')
  const [intakes,setIntakes] = useState<{id:string;kind:string;instruction:string;status:string}[]>([])
  const [items, setItems] = useState<Intent[]>([])
  const [selectedTask, setSelectedTask] = useState<Intent | null>(null)
  const [conversation,setConversation]=useState<ConversationState|null>(null)
  const [filter, setFilter] = useState<'all' | 'succeeded' | 'waiting_user'>('all')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [downloading, setDownloading] = useState('')
  const [downloadError, setDownloadError] = useState<{ id: string; message: string } | null>(null)
  const [grantFor, setGrantFor] = useState<string | null>(null)
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [criteria, setCriteria] = useState('')
  const [assignee, setAssignee] = useState('')
  const [assignees, setAssignees] = useState<Assignee[]>([])
  const [managed, setManaged] = useState<Record<string,boolean>>({})
  const [allowFollowup, setAllowFollowup] = useState(false)
  useEffect(() => { let active=true;const load=()=>requestJson<{run_mode:string;planning_available:boolean;document_worker_online:boolean;workers:{online:boolean;state:string}[]}>('GET','/demo/readiness').then(value=>{if(active){setPlanningAvailable(value.planning_available);setLocalDocumentOnly(value.run_mode==='interactive');setExecutionAvailable(value.run_mode==='interactive'?value.document_worker_online:value.workers.some(worker=>worker.online&&['idle','executing'].includes(worker.state)))}}).catch(()=>{if(active){setPlanningAvailable(false);setExecutionAvailable(false)}});void load();const timer=setInterval(load,15000);return()=>{active=false;clearInterval(timer)} },[])
  const onManaged = useCallback((id:string,value:boolean)=>setManaged(old=>old[id]===value?old:{...old,[id]:value}),[])
  const [artifacts, setArtifacts] = useState<Record<string, Artifact[]>>({})
  const pending = useRef<{ instruction: string; key: string } | null>(null)
  useEffect(() => { void requestJson<Assignee[]>('GET', '/users/assignees').then(rows => {
    setAssignees(rows); setAssignee(current => current || rows[0]?.id || '')
  }).catch(e => setError((e as Error).message)) }, [])
  useEffect(()=>{
    let active=true
    const load=()=>requestJson<typeof intakes>('GET',`/task-intakes?report_id=${encodeURIComponent(reportId)}`)
      .then(rows=>{if(active)setIntakes(rows)}).catch(()=>{})
    void load();const timer=setInterval(load,7000)
    return()=>{active=false;clearInterval(timer)}
  },[reportId])
  useEffect(() => {
    let active = true
    setSelectedTask(null)
    const load = () => request<Intent[]>(`?report_id=${encodeURIComponent(reportId)}&status=${filter}&query=${encodeURIComponent(query)}&page=${page}`)
      .then(rows => {
        if (!active) return
        setItems(rows)
        if (!selected && rows.length) { setSelected(rows[0].id); window.location.hash=`/agent/${rows[0].id}?report=${reportId}` }
        const current = rows.find(row=>row.id===selected)
        if (current) setSelectedTask(current)
        else if (selected) void request<Intent & {report_id:string}>(`/${selected}`).then(item=>{if(active){if(item.report_id!==reportId)throw new Error('任务与关联报告不匹配');setSelectedTask(item)}}).catch(e=>{if(active)setError(e.message)})
      }).catch(e => { if (active) setError(e.message) })
    void load()
    const timer = setInterval(load, 5000)
    return () => { active = false; clearInterval(timer) }
  }, [reportId, filter, query, page, selected])
  useEffect(() => {
    let active = true
    if (selectedTask?.status === 'succeeded') void request<Artifact[]>(`/${selectedTask.id}/artifacts`)
      .then(found => { if(active) setArtifacts(current=>({...current,[selectedTask.id]:found})) })
      .catch(e=>{if(active)setError(e.message)})
    return ()=>{active=false}
  }, [selectedTask?.id, selectedTask?.status])
  useEffect(()=>{
    if(!selectedTask){setConversation(null);return}
    let active=true
    const load=()=>requestJson<ConversationState>('GET',`/agent-executions/${selectedTask.id}/conversation`).then(row=>{if(active)setConversation(row)}).catch(()=>{})
    void load();const timer=setInterval(load,5000)
    return()=>{active=false;clearInterval(timer)}
  },[selectedTask?.id,messageRevision])
  async function createExecution(goal:string,key:string) {
    setBusy(true); setError('')
    try {
      const created = await request<Intent>('', { report_id: reportId, instruction:goal, idempotency_key:key })
      await request(`/${created.id}/plan`, { allow_followup: allowFollowup })
      pending.current = null; setInstruction(''); setIntakeId(''); setFilter('waiting_user'); setPage(0); setSelected(created.id); window.location.hash = `/agent/${created.id}?report=${reportId}`
      setItems(await request<Intent[]>(`?report_id=${encodeURIComponent(reportId)}`))
    } catch (e) { setError((e as Error).message);throw e } finally { setBusy(false) }
  }
  async function submit() {
    setBusy(true);setError('')
    if (pending.current?.instruction !== instruction) pending.current = { instruction, key: crypto.randomUUID() }
    try {
      const kind=/(生成|写|起草|制作|整理|需要|想要).{0,30}(文档|说明书|说明文|报告)/.test(instruction)?'document':/飞书/.test(instruction)?'feishu':''
      if(kind){
        const created=await requestJson<{id:string}>('POST','/task-intakes',
          {body:{report_id:reportId,kind,instruction,request_key:pending.current!.key}})
        setIntakeId(created.id);setInstruction('');pending.current=null
        setIntakes(await requestJson<typeof intakes>('GET',`/task-intakes?report_id=${encodeURIComponent(reportId)}`))
      } else await createExecution(instruction,pending.current!.key)
    }catch(e){setError((e as Error).message)}finally{setBusy(false)}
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
  async function download(id: string, name: string) {
    setDownloading(id); setDownloadError(null)
    try { await downloadBusinessDocument(id, name) }
    catch (e) { setDownloadError({ id, message: (e as Error).message }) }
    finally { setDownloading('') }
  }
  return <>{!standalone && <TrustPanel reportId={reportId}/>}<section className="panel report-section execution-panel">
    {!standalone && <><div className="panel-heading"><h2>交给我的 Agent</h2></div><p>描述目标，Agent 将读取本报告的依据、核验行动前提并起草对应产物。你确认当前版本后，再保存产物并独立回读。</p></>}
    {planningAvailable&&<details className="task-new" open={!!intakeId||(!items.length && !selected)}><summary><span className="task-new-heading">新建办理任务<small>提出目标，核对草稿后再保存产物</small></span><span className="task-new-toggle" aria-hidden="true">＋</span></summary><div className="task-composer"><label className="field"><span className="task-composer-title">希望 Agent 完成什么</span><small>文档或飞书任务缺少具体信息时，Agent 会给出选项并请你补充。</small><textarea value={instruction} maxLength={8000} onChange={e => setInstruction(e.target.value)} placeholder="例如：创建一个飞书跟进任务；或生成一份 Apple 试用前核查说明书。" /></label>
    <label className="plan-entry"><input type="checkbox" checked={allowFollowup} onChange={e=>setAllowFollowup(e.target.checked)}/>允许针对材料缺口自动补查一次</label>
    <div className="task-composer-actions"><span>提交后可检查并修改草稿</span><button className="button button-primary" disabled={busy || !instruction.trim()} onClick={submit}>交给 Agent 规划 →</button></div>
    {!!intakes.length&&<div className="task-intake-history"><strong>待确认的对话</strong>{intakes.filter(item=>item.status!=='consumed').slice(0,5).map(item=><button key={item.id} type="button" aria-pressed={intakeId===item.id} onClick={()=>setIntakeId(item.id)}>{item.kind==='feishu'?'飞书任务':'说明文档'} · {item.instruction.slice(0,36)} · {item.status==='awaiting_input'?'待回答':item.status==='ready'?'待确认':'处理中'}</button>)}</div>}
    {intakeId&&<TaskIntakePanel intakeId={intakeId} onDocumentReady={createExecution}/>}</div></details>}
    {error && <p role="alert">{error}</p>}
    <div className="agent-task-toolbar"><div className="execution-overview" aria-label="筛选执行任务">{([['all', '全部任务'], ['succeeded', '已完成'], ['waiting_user', '规划与待确认']] as const).map(([value, label]) => <button key={value} type="button" aria-pressed={filter === value} onClick={() => { setFilter(value); setPage(0); setSelected('') }}>{label}</button>)}</div>
    <label className="field task-search"><span>搜索任务</span><span className="task-search-control"><span aria-hidden="true">⌕</span><input value={query} onChange={e => {setQuery(e.target.value);setPage(0);setSelected('')}} placeholder="按目标内容查找" />{query&&<button type="button" aria-label="清除搜索" onClick={()=>{setQuery('');setPage(0)}}>×</button>}</span></label></div>
    {!items.length && <p className="execution-empty">当前筛选下没有任务。可以调整筛选，或填写新的办理目标。</p>}
    {items.length > 0 && !items.some(item => filter === 'all' || item.status === filter) && <p className="execution-empty">当前没有{filter === 'succeeded' ? '已完成' : '待授权'}的任务。</p>}
    <div className="agent-task-layout"><aside className="agent-task-list" aria-label="任务列表">{items.map(item => <a key={item.id} aria-current={selected === item.id ? 'page' : undefined} href={`#/agent/${item.id}?report=${reportId}`}><strong>{item.instruction}</strong><small><span className={`task-status-dot state-${item.status}`}/>{labels[item.status]}{item.created_at&&` · ${new Date(item.created_at).toLocaleDateString('zh-CN')}`}</small></a>)}<div className="task-list-pager"><button className="button" disabled={page === 0} onClick={()=>{setPage(page-1);setSelected('')}}>上一页</button><button className="button" disabled={items.length < 20} onClick={()=>{setPage(page+1);setSelected('')}}>下一页</button></div></aside><div className="agent-task-detail">
    {selected && !selectedTask && <p>正在读取选中任务…</p>}
    {(selectedTask ? [selectedTask] : []).map(item => <article key={item.id} className="execution-card" data-task-id={item.id}>
      <div className="execution-card-heading"><div><span className="task-detail-kicker">当前任务</span><h3>办理详情</h3></div><strong className={`execution-badge state-${item.status}`}>{labels[item.status] || '状态待确认'}</strong></div>
      <div className="task-view-tabs" role="tablist" aria-label="任务详情视图" onKeyDown={event=>{if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;event.preventDefault();const next=event.key==='ArrowLeft'||event.key==='Home'?'content':'chat';setTaskViews(old=>({...old,[item.id]:next}));requestAnimationFrame(()=>document.getElementById(`task-${next}-tab-${item.id}`)?.focus())}}><button type="button" role="tab" id={`task-content-tab-${item.id}`} aria-controls={`task-content-${item.id}`} aria-selected={(taskViews[item.id]||'content')==='content'} onClick={()=>setTaskViews(old=>({...old,[item.id]:'content'}))}>任务内容</button><button type="button" role="tab" id={`task-chat-tab-${item.id}`} aria-controls={`task-chat-${item.id}`} aria-selected={taskViews[item.id]==='chat'} onClick={()=>setTaskViews(old=>({...old,[item.id]:'chat'}))}>任务对话{messageLog?.taskId===item.id&&messageLog.messages.length>1?<span className="task-tab-count">{messageLog.messages.length}</span>:null}</button></div>
      <div className="task-view-panel" id={`task-content-${item.id}`} role="tabpanel" aria-labelledby={`task-content-tab-${item.id}`} hidden={taskViews[item.id]==='chat'}>
      <section className="task-requirements" aria-label="任务要求"><div className="task-requirements-heading"><span>任务要求</span><small>原话按提交顺序保留</small></div><article className="task-requirement-original"><strong>原始目标</strong><p className="execution-instruction">{item.instruction}</p><small className="execution-reference">{item.created_at ? `创建于 ${new Date(item.created_at).toLocaleString('zh-CN')}` : '我的任务'}</small></article>{(messageLog?.taskId===item.id?messageLog.messages:[]).filter(message=>message.role==='user'&&!(message.plan_revision==null&&message.content.trim()===item.instruction.trim())).map((message,index)=><article className="task-requirement-update" key={message.id}><div><strong>补充要求 {index+1}</strong><small>{message.plan_revision?`关联草稿第 ${message.plan_revision} 轮`:''}{message.document_version?` · 基于文档第 ${message.document_version} 版`:''} · {new Date(message.created_at).toLocaleString('zh-CN')}</small></div><p>{message.content}</p></article>)}</section>
      <section className="task-group"><h4 className="task-group-title">执行记录</h4>{item.last_error && <details className="execution-history"><summary>查看上次未完成的原因</summary><p>{item.last_error}</p></details>}<ExecutionHistory taskId={item.id} status={item.status}/></section>
      <AgentPlanPanel key={`${conversation?.active_execution_id||item.id}-${messageRevision}`} taskId={conversation?.active_execution_id||item.id} taskStatus={conversation?.active_status||item.status} reportId={reportId} assignees={assignees} onManaged={onManaged} planningAvailable={planningAvailable===true} executionAvailable={executionAvailable} localDocumentOnly={localDocumentOnly}/>
      {artifacts[item.id]?.length > 0 && <section className="task-group"><h4 className="task-group-title">交付产物</h4>{artifacts[item.id]?.map(artifact => <div className="execution-artifact" key={artifact.id}><span>✓ 已验证产物 · 已保存并回读</span><h3>{artifact.display_name}</h3><small>{artifact.artifact_type === 'business_document' ? '说明文档正文与引用快照' : '业务事项与后续办理记录'}</small><div className="artifact-actions"><a className="button button-primary" href={artifact.artifact_type === 'business_document' ? `#/artifacts/${artifact.document_id}` : `#/work-items/${artifact.business_record_id}`}>{artifact.artifact_type === 'business_document'?'阅读文档':'查看事项'} →</a>{artifact.artifact_type === 'business_document'&&artifact.document_id&&<button className="button button-secondary" disabled={downloading===artifact.document_id} onClick={()=>download(artifact.document_id!,artifact.display_name)}>{downloading===artifact.document_id?'正在下载…':'下载 Markdown ↓'}</button>}</div>{artifact.artifact_type==='business_document'&&artifact.document_id&&<FeishuTaskAction documentId={artifact.document_id} initialInstruction={item.instruction}/>} {downloadError?.id===artifact.document_id&&<p role="alert">{downloadError?.message}</p>}</div>)}</section>}
      {conversation?.active_execution_id!==item.id&&conversation&&<div className="execution-artifact"><strong>正在原任务中办理文档修订</strong><p>当前已保存第 {conversation.current_version} 版；本轮状态：{labels[conversation.active_status]||conversation.active_status}。新版确认并回读后才会切换当前文档。</p><ExecutionHistory taskId={conversation.active_execution_id} status={conversation.active_status}/></div>}
      {item.status==='running'&&<details className="execution-history"><summary>执行长时间没有变化？</summary><p>只有执行器失联且任务超过十分钟未更新，才能转入待复核。先查看关联事项，恢复不会重新执行网页操作。</p><button className="button" onClick={()=>recover(item.id)}>检查并恢复中断任务</button></details>}
      {executionAvailable && !localDocumentOnly && item.status === 'waiting_user' && managed[item.id]===false && <button className="button" onClick={() => setGrantFor(item.id)}>手工指定核查事项并授权</button>}
      {grantFor === item.id && managed[item.id]===false && <div className="panel" style={{ padding: 16 }}>
        <p>本次仅授权创建一条后续核查事项。报告中的未核内容仍需在事项中明确为待核。</p>
        <label className="field"><span>事项标题</span><input value={title} maxLength={200} onChange={e => setTitle(e.target.value)} /></label>
        <label className="field"><span>事项正文</span><textarea value={body} maxLength={16000} onChange={e => setBody(e.target.value)} /></label>
        <label className="field"><span>完成条件</span><textarea value={criteria} maxLength={4000} onChange={e => setCriteria(e.target.value)} /></label>
        <label className="field"><span>负责人</span><BaseSelect value={assignee} onChange={setAssignee} label="负责人" options={assignees.map(person => ({value: person.id, label: person.name}))} /></label>
        <button className="button button-primary" disabled={busy || !title.trim() || !body.trim() || !criteria.trim() || !assignee} onClick={() => authorize(item.id)}>授权并排队</button>
        <button className="button" onClick={() => setGrantFor(null)}>收起</button>
      </div>}
      {['waiting_user', 'queued', 'waiting_investigation'].includes(item.status) && <button className="button" onClick={() => cancel(item.id)}>取消任务</button>}
      </div>
      <div className="task-view-panel" id={`task-chat-${item.id}`} role="tabpanel" aria-labelledby={`task-chat-tab-${item.id}`} hidden={taskViews[item.id]!=='chat'}><TaskMessages key={item.id} taskId={item.id} status={item.status} userName={userName} onSaved={()=>setMessageRevision(value=>value+1)} onMessagesChange={messages=>setMessageLog(current=>current?.taskId===item.id&&current.messages.length===messages.length&&current.messages.at(-1)?.id===messages.at(-1)?.id?current:{taskId:item.id,messages})} onViewContent={()=>setTaskViews(old=>({...old,[item.id]:'content'}))} planningAvailable={planningAvailable===true}/></div>
    </article>)}
    </div></div>
  </section>{!standalone && <MediaReviewPanel reportId={reportId}/>}</>
}
