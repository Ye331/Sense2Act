import { useEffect, useState } from 'react'
import { requestJson } from '../../api/client'

type Choice = { name:string; open_id:string }
type Proposal = { question?:string; options?:string[]; refined_instruction?:string; summary_options?:string[];
  description?:string; suggested_assignee_open_id?:string }
type Intake = { id:string; kind:'document'|'feishu'; status:'queued'|'running'|'awaiting_input'|'ready'|'needs_review'|'consumed';
  revision:number; source_hash:string; source_stale:boolean; proposal?:Proposal; assignees:Choice[]; available:boolean;
  instruction:string; answers?:{question:string;answer:string}[] }
type Export = { id:string; status:string; authorization?:{summary:string}; task_url?:string }
type Preview = { available:boolean; export:Export|Record<string,never>; assignees:Choice[] }

export function TaskIntakePanel({ intakeId, onDocumentReady }: { intakeId:string; onDocumentReady:(instruction:string,key:string)=>Promise<void> }) {
  const [intake,setIntake]=useState<Intake|null>(null)
  const [answer,setAnswer]=useState(''),[rewrite,setRewrite]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('')
  const [summary,setSummary]=useState(''),[description,setDescription]=useState(''),[assignee,setAssignee]=useState(''),[tasklist,setTasklist]=useState('')
  const [record,setRecord]=useState<Export|null>(null)
  const [feishuAvailable,setFeishuAvailable]=useState(false)
  useEffect(()=>{setIntake(null);setRecord(null);setFeishuAvailable(false);setAnswer('');setError('')},[intakeId])
  useEffect(()=>{
    if(intake?.status==='ready'&&intake.kind==='feishu'&&intake.proposal){
      setSummary(intake.proposal.summary_options?.[0]||'')
      setDescription(intake.proposal.description||'')
      setAssignee(intake.proposal.suggested_assignee_open_id||intake.assignees?.[0]?.open_id||'')
    }
  },[intake?.revision,intake?.status,intakeId])
  useEffect(()=>{
    let active=true
    const load=async()=>{
      try {
        const next=await requestJson<Intake>('GET',`/task-intakes/${encodeURIComponent(intakeId)}`)
        if(!active)return
        setIntake(next)
        if(next.kind==='feishu'){
          const preview=await requestJson<Preview>('GET',`/task-intakes/${encodeURIComponent(intakeId)}/feishu-task`)
          if(active){setRecord('id' in preview.export?preview.export as Export:null);setFeishuAvailable(preview.available)}
        }
      } catch(e) {if(active)setError((e as Error).message)}
    }
    void load();const timer=setInterval(load,5000)
    return()=>{active=false;clearInterval(timer)}
  },[intakeId])
  async function reply(){
    if(!intake)return
    setBusy(true);setError('')
    try{
      const next=await requestJson<Intake>('POST',`/task-intakes/${encodeURIComponent(intakeId)}/answer`,
        {body:{revision:intake.revision,text:answer}})
      setIntake(next);setAnswer('')
    }catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  async function createFeishu(){
    if(!intake)return
    setBusy(true);setError('')
    try{
      const created=await requestJson<Export>('POST',`/task-intakes/${encodeURIComponent(intakeId)}/feishu-task`,
        {body:{revision:intake.revision,source_hash:intake.source_hash,summary,description,
          assignee_open_id:assignee,tasklist_guid:tasklist}})
      setRecord(created)
    }catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  async function revise(){
    if(!intake)return
    setBusy(true);setError('')
    try {const next=await requestJson<Intake>('POST',`/task-intakes/${encodeURIComponent(intakeId)}/rewrite`,{body:{revision:intake.revision,instruction:rewrite}});setIntake(next);setRewrite('')}
    catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  async function confirmDocument(){
    if(!intake?.proposal?.refined_instruction)return
    const instruction=[`整理后的任务要求：${intake.proposal.refined_instruction}`,
      `用户原始要求：${intake.instruction}`,
      ...(intake.answers||[]).map(item=>`用户回答或修改（${item.question}）：${item.answer}`)].join('\n\n')
    if(instruction.length>8000){setError('完整要求超过任务上限。请把原要求和修改意见合并为一条较短的指令后重新提交。');return}
    setBusy(true);setError('')
    try {await onDocumentReady(instruction,intake.id)}
    catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  if(!intake)return <p role="status">正在读取 Agent 对话…</p>
  const p=intake.proposal
  return <section className="task-intake" aria-label="Agent 补全任务要求">
    <div className="task-intake-heading"><strong>{intake.kind==='feishu'?'飞书任务草稿':'文档任务要求'}</strong><span>第 {intake.revision} 轮</span></div>
    {intake.source_stale&&<p role="alert">调查材料已经变化，请重新发起任务。</p>}
    {['queued','running'].includes(intake.status)&&<p role="status">Agent 正在梳理已有材料和你的要求。本轮暂不能提交修改；草稿出现后可按意见重新起草。</p>}
    {intake.status==='needs_review'&&<p role="alert">本轮起草未完成。请重新描述目标后发起新对话。</p>}
    {intake.status==='awaiting_input'&&p&&<div className="task-intake-question">
      <h3>{p.question}</h3>
      <div className="task-intake-options">{p.options?.map(option=><button type="button" key={option} aria-pressed={answer===option} onClick={()=>setAnswer(option)}>{option}</button>)}</div>
      <label>也可以自己填写<textarea value={answer} maxLength={2000} rows={3} onChange={e=>setAnswer(e.target.value)} placeholder="写下你希望完成的具体任务或文档用途"/></label>
      <button className="button button-primary" disabled={busy||intake.source_stale||answer.trim().length<2} onClick={()=>void reply()}>发送回答，继续起草 →</button>
    </div>}
    {intake.status==='ready'&&p&&intake.kind==='document'&&<div className="task-intake-ready">
      <h3>请确认文档任务要求</h3><p>{p.refined_instruction}</p>
      <small>确认后，Agent 才会读取报告依据、核验条件并起草可保存的说明文档。</small>
      <button className="button button-primary" disabled={busy||intake.source_stale} onClick={()=>void confirmDocument()}>确认并开始文档规划 →</button>
    </div>}
    {intake.status==='ready'&&p&&intake.kind==='feishu'&&(record?<div className="feishu-task-result">
      <strong>{record.status==='verified'?'飞书任务已创建并回读':record.status==='needs_review'?'请先核对飞书中的任务':'等待创建和回读'}</strong>
      {record.task_url&&<a className="button button-primary" href={record.task_url} target="_blank" rel="noopener noreferrer">打开飞书任务 ↗</a>}
    </div>:<div className="task-intake-ready">
      <h3>请核对将发送到飞书的内容</h3>
      <div className="task-intake-options">{p.summary_options?.map(option=><button key={option} type="button" aria-pressed={summary===option} onClick={()=>setSummary(option)}>{option}</button>)}</div>
      <label>任务标题<input value={summary} maxLength={180} onChange={e=>setSummary(e.target.value)}/></label>
      <label>负责人{intake.assignees?.length>0&&<div className="task-intake-options">{intake.assignees.map(person=><button key={person.open_id} type="button" aria-pressed={assignee===person.open_id} onClick={()=>setAssignee(person.open_id)}>{person.name}</button>)}</div>}<input aria-label="飞书负责人 open_id" value={assignee} maxLength={100} onChange={e=>setAssignee(e.target.value)} placeholder="选择负责人或填写真实 open_id"/></label>
      <label>任务说明<textarea value={description} maxLength={2800} rows={10} onChange={e=>setDescription(e.target.value)}/></label>
      <label>飞书清单 GUID（可选）<input value={tasklist} maxLength={100} onChange={e=>setTasklist(e.target.value)}/></label>
      {feishuAvailable&&<button className="button button-primary" disabled={busy||intake.source_stale||summary.trim().length<4||description.trim().length<30||!assignee.trim()} onClick={()=>void createFeishu()}>确认并创建飞书任务</button>}
    </div>)}
    {intake.status==='ready'&&!record&&<div className="task-intake-rewrite"><label>让 Agent 修改这版草稿<textarea value={rewrite} maxLength={1200} rows={3} onChange={e=>setRewrite(e.target.value)} placeholder="例如：把标题写短一些，并把账号地区核查放在前面"/></label><button className="button button-secondary" disabled={busy||intake.source_stale||rewrite.trim().length<4} onClick={()=>void revise()}>按意见重新起草 →</button></div>}
    {error&&<p role="alert" className="feishu-task-error">{error}</p>}
  </section>
}
