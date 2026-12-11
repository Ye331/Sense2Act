import { useCallback, useEffect, useState } from 'react'
import { requestJson } from '../../api/client'
import './agent-plan.css'
import { BaseSelect } from '../BaseSelect'
import { Drawer } from '@base-ui/react/drawer'
import { TaskTrustDetail } from './TaskTrustDetail'

type Draft = { artifact_type?: 'business_document' | 'business_record'; title: string; body: string; completion_criteria: string; assignee_id: string; mode: string; change_reason: string }
type Citation = { kind: string; id: string; url?: string; excerpt?: string; report_id?: string; locator?: { start_ms?: number; end_ms?: number; page?: number } }
type Assessment = { decision?: string; assessment_version?: string; reasons?: string[]; uncertainty?: string[]; scope?: Record<string,string>; citations?: Citation[]; dimensions?: Record<string, { status: string; reason: string }> }
type Requirements = { purpose:string; claim_text:string; scope:Record<string,string>; evidence_ids:string[]; claim_ids:string[]; media_ids:string[]; quotes:{evidence_id:string;text:string}[] }
type Plan = { requirements?: Requirements; state: string; can_reauthorize?: boolean; revision?: number; remaining_rounds?:number; tool_count?: number; source_stale?: boolean; error?: string; followup_id?: string; plan?: { summary?: string; steps?: string[] }; assessment?: Assessment; draft?: Draft; events?: { revision: number; phase: string; created_at: string; payload_json: string }[] }
const phaseNames: Record<string,string> = { not_requested: '尚未自动规划', queued: '等待规划', running: '正在规划与核验', waiting_investigation: '等待补查材料', draft_ready: '草稿待确认', approved: '已确认本版', needs_review: '需要复核', cancelled: '已取消' }
const scopeNames: Record<string,string> = {time:'时间范围',region:'地区',account:'账号条件',version:'版本条件'}
const toolNames: Record<string,string> = { planning_requested:'开始规划', get_evidence:'读取真实证据', request_verification:'完成任务核验', request_followup:'发起定向补查', followup_finished:'补查返回', propose_artifact:'形成产物草稿', draft_edited:'修改并重新检查', approved:'用户确认本版', planning_failed:'规划暂停' }

export function AgentPlanPanel({ taskId, taskStatus, reportId, assignees, onManaged, planningAvailable, executionAvailable, localDocumentOnly }: { taskId: string; taskStatus: string; reportId: string; assignees: {id:string;name:string}[]; onManaged: (id:string,managed:boolean)=>void; planningAvailable:boolean; executionAvailable:boolean; localDocumentOnly:boolean }) {
  const [data,setData]=useState<Plan | null>(null)
  const [draft,setDraft]=useState<Draft | null>(null)
  const [requirements,setRequirements]=useState<Requirements | null>(null)
  const [mediaChoices,setMediaChoices]=useState<{id:string;title:string}[]>([])
  const [previous,setPrevious]=useState<{version:number;title:string;body:string;citations:Citation[]}|null>(null)
  useEffect(()=>{let active=true;setPrevious(null);void requestJson<{parent_document_id?:string;base_document_version?:number}>('GET',`/agent-executions/${taskId}`).then(async task=>{
    if(!task.parent_document_id||!task.base_document_version)return
    const saved=await requestJson<{version:number;document:{title:string;body:string;citations:Citation[]}}> ('GET',`/business-documents/${task.parent_document_id}?version=${task.base_document_version}`)
    if(active)setPrevious({version:saved.version,title:saved.document.title,body:saved.document.body,citations:saved.document.citations||[]})
  }).catch(()=>{});return()=>{active=false}},[taskId])
  useEffect(()=>{let active=true;void requestJson<{media:{id:string;title:string}[]}>('GET',`/reports/${reportId}/task-sources`).then(value=>{if(active)setMediaChoices(value.media)}).catch(()=>{});return()=>{active=false}},[reportId])
  const [dirty,setDirty]=useState(false)
  const [trustOpen,setTrustOpen]=useState(false)
  const [accept,setAccept]=useState(false)
  const [followup,setFollowup]=useState(false)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const path=`/agent-executions/${encodeURIComponent(taskId)}`
  const load=useCallback(async()=>{
    const next=await requestJson<Plan>('GET',path+'/plan')
    setData(next);onManaged(taskId,next.state!=='not_requested')
    return next
  },[path,taskId,onManaged])
  useEffect(()=>{
    let active=true
    const refresh=()=>{if(active)void load().catch(e=>{if(active)setError((e as Error).message)})}
    refresh();const timer=setInterval(refresh,6000)
    return()=>{active=false;clearInterval(timer)}
  },[load])
  useEffect(()=>{setDraft(data?.draft?.title?data.draft:null);setRequirements(data?.requirements||null);setDirty(false);setAccept(false)},[data?.revision,data?.draft?.title])
  async function act(action:'plan'|'save'|'approve') {
    setBusy(true);setError('')
    try {
      if(action==='plan')await requestJson('POST',path+'/plan',{body:{allow_followup:followup}})
      if(action==='save'&&draft) {
        const {title,body,completion_criteria,assignee_id,mode,change_reason,artifact_type}=draft
        await requestJson('PUT',path+'/plan/draft',{body:{revision:data?.revision,draft:{title,body,completion_criteria,assignee_id,mode,change_reason,artifact_type:artifact_type||'business_record'},requirements}})
      }
      if(action==='approve')await requestJson('POST',path+'/approve-plan',{body:{revision:data?.revision,assessment_version:data?.assessment?.assessment_version,accept_alternative:accept}})
      await load()
    }catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  function edit(field:keyof Draft,value:string){setDraft(old=>old?{...old,[field]:value}:old);setDirty(true);setAccept(false)}
  if(!data)return <p className="plan-muted">{error||'正在读取计划状态…'}</p>
  if(data.state==='not_requested')return taskStatus==='waiting_user'&&planningAvailable?<div className="plan-entry"><p>让 Agent 根据目标读取依据、核验并起草产物。</p><label><input type="checkbox" checked={followup} onChange={e=>setFollowup(e.target.checked)}/>允许针对材料缺口自动补查一次</label><button className="button" disabled={busy} onClick={()=>act('plan')}>自动规划与起草</button>{error&&<p role="alert">{error}</p>}</div>:null
  const assessment=data.assessment
  const editable=['draft_ready','needs_review'].includes(data.state)&&taskStatus==='waiting_user'
  const stage=taskStatus==='succeeded'&&data.state==='approved'?4:data.state==='approved'?3:draft?2:assessment?1:0
  const stageLabels=['读取材料','核验条件','起草产物','保存并回读']
  const approvalHint=dirty?'草稿有未保存的修改，请先保存并重新检查。':data.source_stale?'依据已变化，请先重新检查。':data.state==='needs_review'?'请先重新检查本版草稿。':draft?.mode==='investigate_gap'&&!accept?'请先勾选上方的补核办理确认。':''
  return <section className="agent-plan" aria-label="Agent 计划与草稿">
    <div className="plan-heading"><div><span className="plan-eyebrow">个人任务助手 · 每一步都有依据</span><h3>{taskStatus==='succeeded'&&data.state==='approved'?'已交付并回读':phaseNames[data.state]||'状态待确认'}</h3></div><span className="execution-badge">第 {data.revision} 版</span></div>
    <h4 className="plan-group-title">办理进度</h4><ol className="plan-progress" aria-label="规划进度">{stageLabels.map((label,index)=><li key={label} className={index<stage?'is-done':index===stage?'is-current':''} aria-current={index===stage?'step':undefined}><span>{index<stage?'✓':index+1}</span>{label}</li>)}</ol>
    {error&&<p role="alert" className="execution-notice">{error}</p>}
    {data.error&&taskStatus!=='succeeded'&&!['approved','draft_ready'].includes(data.state)&&<div className="execution-notice"><p>本次规划暂停，尚未创建产物。已取得的依据会保留，可查看过程后重新规划。</p><details><summary>查看排查详情</summary><p>{data.error}</p></details></div>}
    {data.source_stale&&taskStatus!=='succeeded'&&<p className="execution-notice">依据已变化，旧草稿不能继续授权。请重新规划或保存修改并重新检查。</p>}
    {data.source_stale&&taskStatus==='succeeded'&&<details className="execution-history"><summary>查看交付后的材料变化</summary><p>关联材料与授权时的快照已有差异；已交付文档仍保留当时的正文与引用。若需更新结论，请重新发起核查。</p></details>}
    <div className="plan-steps"><h4>当前计划</h4><p>{data.plan?.summary||'Agent 将先读取材料，再核验行动前提。'}</p><ol>{data.plan?.steps?.map((step,index)=><li key={index}>{step}</li>)}</ol>{data.followup_id&&<a href={`#/tasks/${data.followup_id}`}>查看补查进度 →</a>}</div>
    <div className="plan-trust-link"><div><h4>本次核验过程</h4><p>{assessment ? `已关联 ${assessment.citations?.length||0} 条依据；${assessment.uncertainty?.length||0} 项条件仍需关注。` : '等待本次任务形成检查记录。'}</p>{assessment?.uncertainty?.length ? <small>待核条件：{assessment.uncertainty[0]}</small> : null}</div><button className="button button-primary" onClick={() => setTrustOpen(true)}>查看本次核验过程 →</button></div>
    {draft&&<div className="plan-draft"><div className="plan-delivery-type"><span aria-hidden="true">▤</span><div><strong>{draft.artifact_type === 'business_document' ? '交付说明文档' : '交付业务事项'}</strong><p>{draft.artifact_type === 'business_document' ? '保存正文与引用快照，完成后可阅读和下载。' : '保存事项与后续办理要求。'}</p></div></div><div className="plan-heading"><h4>{draft.artifact_type === 'business_document' ? '说明文档草稿' : '事项草稿'}</h4><span>第 {data.revision} 版</span></div>{draft.change_reason&&<p className="plan-change"><strong>本版调整依据</strong><br/>{draft.change_reason}</p>}{editable&&draft.mode==='investigate_gap'&&<label className="plan-gap-consent"><input type="checkbox" checked={accept} onChange={e=>setAccept(e.target.checked)}/><span><strong>确认按补核草稿办理</strong><small>这表示交付待核条件和后续核查建议，不代表原前提已成立。</small></span></label>}
      {previous&&<details className="document-revision-diff" open><summary>与已保存第 {previous.version} 版逐段比较</summary>{previous.title!==draft.title&&<p><del>标题：{previous.title}</del><ins>标题：{draft.title}</ins></p>}{(()=>{const before=previous.body.split(/\n\s*\n/).filter(Boolean),after=draft.body.split(/\n\s*\n/).filter(Boolean);return <div className="document-diff-columns"><div><strong>旧版删改</strong>{before.filter(part=>!after.includes(part)).slice(0,20).map((part,index)=><p key={index}><del>{part}</del></p>)}</div><div><strong>新版增加</strong>{after.filter(part=>!before.includes(part)).slice(0,20).map((part,index)=><p key={index}><ins>{part}</ins></p>)}</div></div>})()}{(()=>{const key=(item:Citation)=>JSON.stringify([item.id,item.excerpt,item.locator]),before=previous.citations,after=assessment?.citations||[],added=after.filter(item=>!before.some(old=>key(old)===key(item))),removed=before.filter(item=>!after.some(now=>key(now)===key(item)));const label=(item:Citation)=>{let source=item.kind==='media_review'?'媒体观察':'原文来源';try{if(item.url)source=new URL(item.url).hostname}catch{}return `${source} · ${(item.excerpt||'已保存定位').slice(0,100)}`};return <div className="document-source-diff"><strong>引用来源变化</strong>{!added.length&&!removed.length?<p>引用集合未变</p>:<><div><span>本版新增</span>{added.length?added.map((item,index)=><p key={index}>{label(item)}</p>):<p>无</p>}</div><div><span>本版移除</span>{removed.length?removed.map((item,index)=><p key={index}>{label(item)}</p>):<p>无</p>}</div></>}</div>})()}</details>}
      {editable?<><div className="plan-document-body"><label className="field"><span>标题</span><input aria-label="标题" value={draft.title} maxLength={200} onChange={e=>edit('title',e.target.value)}/></label><label className="field"><span>正文</span><textarea aria-label="正文" value={draft.body} maxLength={8000} onChange={e=>edit('body',e.target.value)}/></label></div><div className="plan-requirements"><h5>交付要求</h5><label className="field"><span>完成条件</span><textarea aria-label="完成条件" value={draft.completion_criteria} maxLength={2000} onChange={e=>edit('completion_criteria',e.target.value)}/></label><label className="field"><span>负责人</span><BaseSelect value={draft.assignee_id} onChange={v => edit('assignee_id', v)} label="负责人" options={assignees.map(p => ({value: p.id, label: p.name}))} /></label></div>{requirements&&<details className="plan-citations"><summary>修改适用范围与媒体引用</summary>{Object.entries(requirements.scope).map(([key,value])=><label className="field" key={key}><span>{scopeNames[key]||key}</span><input value={value} onChange={e=>{setRequirements({...requirements,scope:{...requirements.scope,[key]:e.target.value}});setDirty(true);setAccept(false)}}/></label>)}{mediaChoices.map(media=><label className="plan-entry" key={media.id}><input type="checkbox" checked={requirements.media_ids.includes(media.id)} onChange={e=>{setRequirements({...requirements,media_ids:e.target.checked?[...requirements.media_ids,media.id]:requirements.media_ids.filter(id=>id!==media.id)});setDirty(true);setAccept(false)}}/>{media.title}</label>)}<p>更改后需保存并重新核验；来源、用途和旧授权仍受版本检查。</p></details>}</>:<><div className="plan-document-body"><h4>{draft.title}</h4><p className="plan-text">{draft.body}</p></div><div className="plan-requirements"><h5>交付要求</h5><dl><div><dt>完成条件</dt><dd>{draft.completion_criteria}</dd></div><div><dt>负责人</dt><dd>{assignees.find(p=>p.id===draft.assignee_id)?.name||'已记录负责人'}</dd></div></dl></div></>}
      {editable&&<div className="plan-actions"><div><button className="button" disabled={busy||(!dirty&&!data.source_stale&&data.state!=='needs_review')} onClick={()=>act('save')}>{data.state==='needs_review'?'重新检查本版草稿':'保存修改并重新检查'}</button><button className="button button-primary" style={{display:executionAvailable&&(!localDocumentOnly||draft.artifact_type==="business_document")?undefined:"none"}} disabled={busy||dirty||data.source_stale||(data.state!=='draft_ready'&&!data.can_reauthorize)||(draft.mode==='investigate_gap'&&!accept)} onClick={()=>act('approve')}>{data.can_reauthorize?'重新确认':'确认'}第 {data.revision} 版并执行</button></div>{approvalHint&&<small className="plan-action-hint" role="status">{approvalHint}</small>}<small>仅授权保存当前确认的产物。保存并回读匹配后，执行任务才会完成。</small></div>}
    </div>}
    {planningAvailable&&['needs_review','draft_ready'].includes(data.state)&&taskStatus==='waiting_user'&&<div className="plan-entry"><button className="button" disabled={busy||data.remaining_rounds===0} onClick={()=>act('plan')}>重新规划</button><small>本轮还可自动规划 {data.remaining_rounds??0} 次；达到上限后可直接编辑已有草稿并重新检查。</small></div>}
    <details className="execution-history"><summary>查看办理过程 · {data.tool_count||0} 次实际检查与起草</summary><ol>{data.events?.map((event,index)=><li key={index}><time>{new Date(event.created_at).toLocaleString('zh-CN')}</time><p>{toolNames[event.phase]||'任务状态更新'} · 第 {event.revision} 版</p></li>)}</ol></details>
    <Drawer.Root open={trustOpen} onOpenChange={setTrustOpen}><Drawer.Portal><Drawer.Backdrop className="drawer-backdrop" /><Drawer.Popup className="drawer-panel"><div className="drawer-head"><Drawer.Title className="drawer-title">本次核验过程</Drawer.Title><Drawer.Close className="drawer-close" aria-label="关闭">×</Drawer.Close></div><TaskTrustDetail taskId={taskId} reportId={reportId} /></Drawer.Popup></Drawer.Portal></Drawer.Root>
  </section>
}
