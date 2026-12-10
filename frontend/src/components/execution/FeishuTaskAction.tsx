import { useEffect, useRef, useState } from 'react'
import { requestJson } from '../../api/client'

type Grant = { document_hash:string; summary:string; description:string; assignee_open_id:string; tasklist_guid:string }
type Export = { id:string; status:'queued'|'running'|'needs_review'|'verified'; authorization:Grant; task_guid?:string; task_url?:string }
type Choice = { name:string; open_id:string }
type Preview = { available:boolean; proposal:Grant; assignees:Choice[]; export:Export|Record<string,never> }
type Draft = { revision:number; instruction:string; status:'queued'|'running'|'ready'|'needs_review'; proposal?: { summary_options:string[]; description:string; suggested_assignee_open_id:string; question:string } }
type DraftPreview = { available:boolean; assignees:Choice[]; draft:Draft|Record<string,never> }

export function FeishuTaskAction({ documentId, initialInstruction = '' }: { documentId:string; initialInstruction?:string }) {
  const [ready,setReady]=useState(false),[draftAvailable,setDraftAvailable]=useState(false)
  const [grant,setGrant]=useState<Grant|null>(null),[record,setRecord]=useState<Export|null>(null)
  const [draft,setDraft]=useState<Draft|null>(null),[choices,setChoices]=useState<Choice[]>([])
  const [instruction,setInstruction]=useState(initialInstruction.slice(0,1200))
  const [busy,setBusy]=useState(false),[error,setError]=useState('')
  const appliedRevision=useRef(0),autoRequested=useRef(false)
  useEffect(()=>{
    let active=true
    setGrant(null);setRecord(null);setDraft(null);setInstruction(initialInstruction.slice(0,1200))
    appliedRevision.current=0;autoRequested.current=false
    const load=()=>Promise.all([
      requestJson<Preview>('GET',`/business-documents/${encodeURIComponent(documentId)}/feishu-task`),
      requestJson<DraftPreview>('GET',`/business-documents/${encodeURIComponent(documentId)}/feishu-task-draft`),
    ]).then(([value,draftValue])=>{
      if(!active)return
      setReady(value.available);setDraftAvailable(draftValue.available);setChoices(draftValue.assignees)
      setRecord('id' in value.export?value.export as Export:null)
      setGrant(previous=>previous?.document_hash===value.proposal.document_hash?previous:value.proposal)
      const next='status' in draftValue.draft?draftValue.draft as Draft:null
      setDraft(next)
      if(next?.status==='ready'&&next.proposal&&appliedRevision.current!==next.revision){
        appliedRevision.current=next.revision
        setGrant(previous=>previous?{...previous,summary:next.proposal!.summary_options[0],
          description:next.proposal!.description,
          assignee_open_id:next.proposal!.suggested_assignee_open_id||previous.assignee_open_id}:previous)
      }
    }).catch(e=>{if(active)setError(e.message)})
    void load()
    const timer=setInterval(load,5000)
    return()=>{active=false;clearInterval(timer)}
  },[documentId,initialInstruction])
  useEffect(()=>{
    if(!draftAvailable||!ready||record||draft||!initialInstruction.includes('飞书')||autoRequested.current)return
    autoRequested.current=true
    void requestJson<Draft>('POST',`/business-documents/${encodeURIComponent(documentId)}/feishu-task-draft`,
      {body:{instruction:initialInstruction.slice(0,1200)}}).then(setDraft).catch(e=>setError(e.message))
  },[documentId,initialInstruction,draftAvailable,ready,record,draft])
  if(!ready&&!record)return null
  async function requestDraft() {
    setBusy(true);setError('')
    try {
      const created=await requestJson<Draft>('POST',`/business-documents/${encodeURIComponent(documentId)}/feishu-task-draft`,
        {body:{instruction,regenerate:true}})
      setDraft(created)
    }catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  async function submit() {
    if(!grant)return
    setBusy(true);setError('')
    try {
      const created=await requestJson<Export>('POST',`/business-documents/${encodeURIComponent(documentId)}/feishu-task`,{body:grant})
      setRecord(created)
    }catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  return <section className="panel feishu-task-action" aria-label="飞书跟进任务">
    <span className="section-kicker">外部业务办理</span><h2>创建飞书跟进任务</h2>
    {record ? <div className="feishu-task-result">
      <strong>{record.status==='verified'?'飞书任务已创建并回读':record.status==='needs_review'?'请先核对飞书中的任务':record.status==='running'?'正在回读飞书任务':'等待本机执行'}</strong>
      <p>{record.status==='needs_review'?'写入结果尚未确认，系统不会自动重复创建。':record.authorization.summary}</p>
      {record.status==='verified'&&record.task_url&&<a className="button button-primary" href={record.task_url} target="_blank" rel="noopener noreferrer">打开飞书任务 ↗</a>}
      {record.status==='needs_review'&&record.task_url&&<a className="text-link" href={record.task_url} target="_blank" rel="noopener noreferrer">检查已返回的任务编号 ↗</a>}
    </div> : grant&&<>
      {draftAvailable&&<div className="feishu-draft-composer">
        <label>告诉 Agent 如何安排这条飞书任务<textarea value={instruction} maxLength={1200} rows={3} onChange={e=>setInstruction(e.target.value)} placeholder="例如：安排 Apple 试用前核查，重点确认地区、账号、设备和版本条件。"/></label>
        <button className="button button-secondary" disabled={busy||instruction.trim().length<4||draft?.status==='queued'||draft?.status==='running'} onClick={()=>void requestDraft()}>{draft?.status==='ready'?'重新起草建议':'让 Agent 起草任务'}</button>
        {draft&&['queued','running'].includes(draft.status)&&<p role="status">Agent 正在根据已保存文档起草任务字段…</p>}
        {draft?.status==='ready'&&draft.proposal&&<div className="feishu-draft-suggestions"><strong>Agent 提议的任务标题</strong><div>{draft.proposal.summary_options.map((option,index)=><button key={`${index}-${option}`} type="button" aria-pressed={grant.summary===option} onClick={()=>setGrant({...grant,summary:option})}>{option}</button>)}</div>{draft.proposal.question&&<p>{draft.proposal.question}</p>}</div>}
      </div>}
      <p>以下内容会在你确认后发送到飞书。请核对负责人、任务清单和正文；未知条件仍须写成待核。</p>
      {choices.length>0&&<div className="feishu-assignee-choices"><strong>负责人选项</strong><div>{choices.map(choice=><button key={choice.open_id} type="button" aria-pressed={grant.assignee_open_id===choice.open_id} onClick={()=>setGrant({...grant,assignee_open_id:choice.open_id})}>{choice.name}</button>)}</div></div>}
      <div className="feishu-task-fields">
        <label>任务标题<input value={grant.summary} maxLength={180} onChange={e=>setGrant({...grant,summary:e.target.value})}/></label>
        <label>飞书负责人 open_id<input value={grant.assignee_open_id} maxLength={100} onChange={e=>setGrant({...grant,assignee_open_id:e.target.value})}/></label>
        <label>飞书清单 GUID（可选）<input value={grant.tasklist_guid} maxLength={100} onChange={e=>setGrant({...grant,tasklist_guid:e.target.value})}/></label>
        <label className="feishu-task-description">将发送的任务说明<textarea value={grant.description} maxLength={2800} rows={12} onChange={e=>setGrant({...grant,description:e.target.value})}/></label>
      </div>
      <button className="button button-primary" onClick={()=>void submit()} disabled={busy||!grant.assignee_open_id.trim()||grant.summary.trim().length<4||grant.description.trim().length<30}>确认并创建飞书任务</button>
    </>}
    {error&&<p role="alert" className="feishu-task-error">{error}</p>}
  </section>
}
