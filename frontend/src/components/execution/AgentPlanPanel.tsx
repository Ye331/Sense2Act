import { useCallback, useEffect, useState } from 'react'
import { requestJson } from '../../api/client'
import './agent-plan.css'

type Draft = { title: string; body: string; completion_criteria: string; assignee_id: string; mode: string; change_reason: string }
type Citation = { kind: string; id: string; url?: string; excerpt?: string; report_id?: string; locator?: { start_ms?: number; end_ms?: number; page?: number } }
type Assessment = { decision?: string; assessment_version?: string; reasons?: string[]; uncertainty?: string[]; scope?: Record<string,string>; citations?: Citation[]; dimensions?: Record<string, { status: string; reason: string }> }
type Plan = { state: string; revision?: number; tool_count?: number; source_stale?: boolean; error?: string; followup_id?: string; plan?: { summary?: string; steps?: string[] }; assessment?: Assessment; draft?: Draft; events?: { revision: number; phase: string; created_at: string; payload_json: string }[] }
const phaseNames: Record<string,string> = { not_requested: '尚未自动规划', queued: '等待规划', running: '正在规划与核验', waiting_investigation: '等待补查材料', draft_ready: '草稿待确认', approved: '已确认本版', needs_review: '需要复核', cancelled: '已取消' }
const dimensionNames: Record<string,string> = { content_authenticity:'内容真实性', factual_accuracy:'事实真实性', context_consistency:'语境一致性', source_reliability:'来源可靠性', evidence_sufficiency:'证据充分性' }
const stateNames: Record<string,string> = { supported:'支持', refuted:'反驳', inconclusive:'未定', not_checked:'未检查' }
const decisionNames: Record<string,string> = { eligible:'适用于所列用途', condition_not_met:'原前提不成立', unknown:'未知，仍需核对' }
const scopeNames: Record<string,string> = {time:'时间范围',region:'地区',account:'账号条件',version:'版本条件'}
const scopeValues: Record<string,string> = {historical:'历史资料，不代表当前状态',unknown:'尚未核实',not_specified:'材料未说明',not_applicable:'本用途不适用'}
const toolNames: Record<string,string> = { planning_requested:'开始规划', get_evidence:'读取真实证据', request_verification:'完成任务核验', request_followup:'发起定向补查', followup_finished:'补查返回', propose_artifact:'形成事项草稿', draft_edited:'修改并重新检查', approved:'用户确认本版', planning_failed:'规划暂停' }

export function AgentPlanPanel({ taskId, taskStatus, assignees, onManaged }: { taskId: string; taskStatus: string; assignees: {id:string;name:string}[]; onManaged: (id:string,managed:boolean)=>void }) {
  const [data,setData]=useState<Plan | null>(null)
  const [draft,setDraft]=useState<Draft | null>(null)
  const [dirty,setDirty]=useState(false)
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
  useEffect(()=>{setDraft(data?.draft?.title?data.draft:null);setDirty(false);setAccept(false)},[data?.revision,data?.draft?.title])
  async function act(action:'plan'|'save'|'approve') {
    setBusy(true);setError('')
    try {
      if(action==='plan')await requestJson('POST',path+'/plan',{body:{allow_followup:followup}})
      if(action==='save'&&draft) {
        const {title,body,completion_criteria,assignee_id,mode,change_reason}=draft
        await requestJson('PUT',path+'/plan/draft',{body:{revision:data?.revision,draft:{title,body,completion_criteria,assignee_id,mode,change_reason}}})
      }
      if(action==='approve')await requestJson('POST',path+'/approve-plan',{body:{revision:data?.revision,assessment_version:data?.assessment?.assessment_version,accept_alternative:accept}})
      await load()
    }catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  function edit(field:keyof Draft,value:string){setDraft(old=>old?{...old,[field]:value}:old);setDirty(true);setAccept(false)}
  if(!data)return <p className="plan-muted">{error||'正在读取计划状态…'}</p>
  if(data.state==='not_requested')return taskStatus==='waiting_user'?<div className="plan-entry"><p>让 Agent 根据目标读取依据、核验并起草事项。</p><label><input type="checkbox" checked={followup} onChange={e=>setFollowup(e.target.checked)}/>允许针对材料缺口自动补查一次</label><button className="button" disabled={busy} onClick={()=>act('plan')}>自动规划与起草</button>{error&&<p role="alert">{error}</p>}</div>:null
  const assessment=data.assessment
  const editable=['draft_ready','needs_review'].includes(data.state)&&taskStatus==='waiting_user'
  const stage=data.state==='approved'?3:draft?2:assessment?1:0
  const stageLabels=['读取材料','核验条件','起草事项','确认执行']
  return <section className="agent-plan" aria-label="Agent 计划与草稿">
    <div className="plan-heading"><div><span className="plan-eyebrow">个人任务助手 · 每一步都有依据</span><h3>{phaseNames[data.state]||'状态待确认'}</h3></div><span className="execution-badge">第 {data.revision} 版</span></div>
    <ol className="plan-progress" aria-label="规划进度">{stageLabels.map((label,index)=><li key={label} className={index<stage?'is-done':index===stage?'is-current':''} aria-current={index===stage?'step':undefined}><span>{index<stage?'✓':index+1}</span>{label}</li>)}</ol>
    {error&&<p role="alert" className="execution-notice">{error}</p>}
    {data.error&&<div className="execution-notice"><p>本次规划暂停，尚未创建事项。已取得的依据会保留，可查看过程后重新规划。</p><details><summary>查看排查详情</summary><p>{data.error}</p></details></div>}
    {data.source_stale&&<p className="execution-notice">依据已变化，旧草稿不能继续授权。请重新规划或保存修改并重新检查。</p>}
    <div className="plan-columns"><div className="plan-steps"><h4>当前计划</h4><p>{data.plan?.summary||'Agent 将先读取材料，再核验行动前提。'}</p><ol>{data.plan?.steps?.map((step,index)=><li key={index}>{step}</li>)}</ol>{data.followup_id&&<a href={`#/tasks/${data.followup_id}`}>查看补查进度 →</a>}</div>
    <div className="plan-assessment"><h4>核验对本次任务的影响</h4>{assessment?.decision?<><strong className={`execution-badge state-${assessment.decision}`}>{decisionNames[assessment.decision]||'结论待复核'}</strong>{assessment.reasons?.map((r,i)=><p key={i}>{r}</p>)}<div className="plan-dimension-list">{Object.keys(dimensionNames).filter(key=>assessment.dimensions?.[key]).map(key=>{const value=assessment.dimensions![key];return <details key={key}><summary>{dimensionNames[key]}<span className={`state-${value.status}`}>{stateNames[value.status]||'状态待复核'}</span></summary><p>{value.reason}</p></details>})}</div></>:<p>等待实际核验结果；尚未认定行动前提成立。</p>}</div></div>
    {assessment?.decision&&<details className="plan-citations"><summary>适用范围与尚未核实的条件</summary><dl>{Object.entries(assessment.scope||{}).map(([key,value])=><div key={key}><dt>{scopeNames[key]||'其他条件'}</dt><dd>{scopeValues[value]||value}</dd></div>)}</dl><ul>{assessment.uncertainty?.map((text,index)=><li key={index}>{text}</li>)}</ul></details>}
    {draft&&<div className="plan-draft"><div className="plan-heading"><h4>事项草稿</h4><span>{draft.mode==='investigate_gap'?'补核建议 · 原前提仍未成立或未知':'限定用途记录'}</span></div><p className="plan-change"><strong>计划调整依据：</strong>{draft.change_reason}</p>
      {editable?<><label className="field"><span>标题</span><input aria-label="标题" value={draft.title} maxLength={200} onChange={e=>edit('title',e.target.value)}/></label><label className="field"><span>正文</span><textarea aria-label="正文" value={draft.body} maxLength={8000} onChange={e=>edit('body',e.target.value)}/></label><label className="field"><span>完成条件</span><textarea aria-label="完成条件" value={draft.completion_criteria} maxLength={2000} onChange={e=>edit('completion_criteria',e.target.value)}/></label><label className="field"><span>负责人</span><select aria-label="负责人" value={draft.assignee_id} onChange={e=>edit('assignee_id',e.target.value)}>{assignees.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label></>:<><h4>{draft.title}</h4><p className="plan-text">{draft.body}</p><p className="plan-text"><strong>完成条件：</strong>{draft.completion_criteria}</p><p>负责人：{assignees.find(p=>p.id===draft.assignee_id)?.name||'已记录负责人'}</p></>}
      <details className="plan-citations"><summary>查看核验依据与定位（{assessment?.citations?.length||0}）</summary>{assessment?.citations?.map((c,index)=><div key={c.kind+c.id}><strong>依据 {index+1} · </strong>{c.url&&/^https:\/\//.test(c.url)?<a href={c.url} target="_blank" rel="noreferrer">打开原始来源 →</a>:<button className="plan-link" onClick={()=>window.dispatchEvent(new CustomEvent('sense2act:show-media',{detail:c.id}))}>查看媒体参考比对 →</button>}{c.locator?.start_ms!==undefined&&<small> 视频 {Math.floor(c.locator.start_ms/1000)}–{Math.floor((c.locator.end_ms||c.locator.start_ms)/1000)} 秒</small>}{c.locator?.page&&<small> 第 {c.locator.page} 页</small>}<p>{c.excerpt||'在本报告媒体核验区查看参考比对结果。'}</p></div>)}</details>
      {editable&&<div className="plan-actions">{draft.mode==='investigate_gap'&&<label><input type="checkbox" checked={accept} onChange={e=>setAccept(e.target.checked)}/>我确认按补核草稿办理；这不代表原前提成立。</label>}<div><button className="button" disabled={busy||(!dirty&&!data.source_stale&&data.state!=='needs_review')} onClick={()=>act('save')}>{data.state==='needs_review'?'重新检查本版草稿':'保存修改并重新检查'}</button><button className="button button-primary" disabled={busy||dirty||data.source_stale||data.state!=='draft_ready'||(draft.mode==='investigate_gap'&&!accept)} onClick={()=>act('approve')}>确认第 {data.revision} 版并执行</button></div><small>仅授权创建这一条内部事项。保存并回读匹配后，执行任务才会完成。</small></div>}
    </div>}
    {['needs_review','draft_ready'].includes(data.state)&&taskStatus==='waiting_user'&&<button className="button" disabled={busy} onClick={()=>act('plan')}>重新规划</button>}
    <details className="execution-history"><summary>查看办理过程 · {data.tool_count||0} 次实际检查与起草</summary><ol>{data.events?.map((event,index)=><li key={index}><time>{new Date(event.created_at).toLocaleString('zh-CN')}</time><p>{toolNames[event.phase]||'任务状态更新'} · 第 {event.revision} 版</p></li>)}</ol></details>
  </section>
}
