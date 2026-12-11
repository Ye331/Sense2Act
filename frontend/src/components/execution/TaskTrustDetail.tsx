import { useEffect, useState } from 'react'
import { requestJson } from '../../api/client'
import { EvidenceReader, evidenceLocation, safeSourceUrl, sourceHost } from './EvidenceReader'

const names:Record<string,string>={content_authenticity:'内容真实性',factual_accuracy:'事实真实性',context_consistency:'语境一致性',source_reliability:'来源可靠性',evidence_sufficiency:'证据充分性'}
const statuses:Record<string,string>={supported:'支持',refuted:'反驳',inconclusive:'未定',not_checked:'未检查'}
type Citation={id:string;kind:string;url?:string;excerpt?:string;locator?:unknown;retrieved_at?:string;report_id?:string}
type Plan={requirements?:{purpose:string;claim_text:string};assessment?:{decision:string;reasons:string[];uncertainty:string[];dimensions:Record<string,{status:string;reason:string;evidence_ids?:string[]}>;citations:Citation[];checked_at?:string;source_groups?:Record<string,string[]>};draft?:{title:string;change_reason:string}}
export function TaskTrustDetail({taskId,reportId}:{taskId:string;reportId:string}) {
  const [plan,setPlan]=useState<Plan|null>(null),[goal,setGoal]=useState(''),[error,setError]=useState('')
  const [dimension,setDimension]=useState('evidence_sufficiency'),[citation,setCitation]=useState<Citation|null>(null)
  useEffect(()=>{let active=true;setPlan(null);setError('');setCitation(null)
    void Promise.all([requestJson<Plan>('GET',`/agent-executions/${taskId}/plan`),requestJson<{instruction:string;report_id:string}>('GET',`/agent-executions/${taskId}`)])
      .then(([value,task])=>{if(task.report_id!==reportId)throw new Error('任务与报告不匹配');if(active){setPlan(value);setGoal(task.instruction)}}).catch(e=>{if(active)setError(e.message)})
    return()=>{active=false}
  },[taskId,reportId])
  const assessment=plan?.assessment, selected=assessment?.dimensions?.[dimension]
  const linked = new Set(selected?.status === 'not_checked' ? [] : selected?.evidence_ids || [])
  const references = assessment?.citations || []
  const relevant = references.filter(item=>linked.has(item.id))
  const other = references.filter(item=>!linked.has(item.id))
  const renderCitation = (item:Citation) => {
    const index=references.indexOf(item)
    const associated=linked.has(item.id)
    const context=associated ? `${names[dimension]}的登记参考材料。检查记录：${selected?.reason || '未记录具体观察。'}` : item.kind==='media_review' ? '本次任务引用的媒体观察，用于回看给定片段与参考文件的比较。' : '本次任务引用的来源材料；当前维度未登记针对该材料的检查关联。'
    const root=Object.entries(assessment?.source_groups||{}).find(([,ids])=>ids.includes(item.id))?.[0]
    return <div className="trust-citation-entry" key={`${item.kind}-${item.id}-${index}`}>
      <button className="trust-citation-choice" aria-expanded={citation===item} onClick={()=>setCitation(citation===item?null:item)}>
        <strong>依据 {index+1} · {item.kind==='media_review'?'媒体观察':'来源摘录'}</strong>
        <small>{item.kind==='media_review'?'媒体核验记录':sourceHost(item.url)} · {evidenceLocation(item.locator)}</small>
        <span className="citation-purpose">{associated ? `用于对照：${names[dimension]}的检查记录` : item.kind==='media_review' ? '用于回看：片段与参考的实际比对' : '用于补充阅读：任务采用的原始材料'}</span>
        <span className="citation-preview">{item.excerpt?.slice(0,120)||'查看已保存的引用定位。'}{(item.excerpt?.length||0)>120?'…':''}</span>
        <em>阅读完整依据 →</em>
      </button>
      {citation===item&&<EvidenceReader onClose={()=>setCitation(null)} evidence={{title:item.kind==='media_review'?'媒体参考观察':sourceHost(item.url),context,excerpt:item.excerpt||'',location:evidenceLocation(item.locator),locator:item.locator,
        limit:item.kind==='media_review'?'仅适用于记录所列的片段、参考文件及抽样范围，不能据此证明事件或陈述真实。':'本条展示已保存的引用及其检查关联；具体支持程度以检查记录为准，不能凭引用关联认定整个业务前提成立。',
        href:item.kind==='media_review'?`#/media?report=${encodeURIComponent(item.report_id||reportId)}&task=${taskId}&review=${item.id}`:safeSourceUrl(item.url),linkLabel:item.kind==='media_review'?'打开实际媒体观察 →':'打开原始来源 ↗',
        metadata:[...(item.retrieved_at?[{label:'采集时间',value:new Date(item.retrieved_at).toLocaleString('zh-CN')}]:[]),...(root?[{label:'登记来源关系',value:root}]:[])]}}/>}
    </div>
  }
  return <section className="panel task-trust-detail"><h2>本次任务的核验与调整</h2>{error&&<p role="alert">{error}</p>}
    <div className="trust-story-card"><span className="trust-story-number">01 / 原始目标</span><h3>原始办理目标</h3><p>{goal||'正在读取任务目标。'}</p></div>
    <div className="trust-story-card"><span className="trust-story-number">02 / 检查问题</span><h3>本次检查什么</h3><p>{plan?.requirements?.claim_text || '本次任务尚未形成核验问题。'}</p><small>本次用途：{{source_record:'历史资料整理',current_availability:'当前可用条件核查',claim_check:'事实前提核查',reference_consistency:'给定媒体参考一致性'}[plan?.requirements?.purpose||'']||'等待规划明确'}</small></div>
    <div className="trust-story-card trust-check-workbench"><span className="trust-story-number">03 / 检查过程与依据</span><h3>各维度检查内容</h3><nav className="workspace-tabs dimension-tabs" aria-label="本次任务核验维度">{Object.entries(names).map(([key,label])=><button className="button" key={key} aria-pressed={dimension===key} onClick={()=>{setDimension(key);setCitation(null)}}>{label}</button>)}</nav>
      <section className="trust-selected-check"><h4>{names[dimension]}检查内容</h4><p>{dimension==='content_authenticity'&&selected?.status==='not_checked'?'本次没有可作为内容真实性验证结果的检查记录；已完成的材料和媒体观察可在下方任务引用中查看。':selected?.reason||'本次没有该维度的检查记录。'}</p>{assessment?.checked_at&&<small>检查时间：{new Date(assessment.checked_at).toLocaleString('zh-CN')}</small>}<details><summary>原始记录与状态</summary><p>{names[dimension]}：{selected?statuses[selected.status]||selected.status:'未检查'}</p>{selected?.reason&&<p>{selected.reason}</p>}{dimension==='content_authenticity'&&<p>来源与媒体参考观察不能替代专业内容真实性验证。</p>}</details></section>
      <div className="trust-linked-heading"><h4>本维度参考材料</h4><span>{relevant.length} 条引用</span></div>
      <p className="trust-link-explanation">按检查记录中的引用关联展示；不同维度可能共用材料，关联本身不代表已证实。</p>
      {relevant.length?<div className="trust-citation-list">{relevant.map(renderCitation)}</div>:<p className="trust-empty">{selected?.status==='not_checked'?'本维度没有已执行的检查可关联。':'本维度没有登记可定位的引用关联。'}其他任务引用保留在下方。</p>}
    </div>
    <div className="trust-story-card"><span className="trust-story-number">04 / 补充阅读</span><h3>其他任务引用与媒体观察</h3><p>以下材料由本次任务引用，未列入当前维度的检查关联。</p><details className="trust-other-citations" key={dimension}><summary>查看其他任务引用（{other.length} 条）</summary><div className="trust-citation-list">{other.map(renderCitation)}</div>{!other.length&&<p>当前没有其他引用。</p>}</details></div>
    <div className="trust-story-card"><span className="trust-story-number">05 / 行动调整</span><h3>对行动有什么影响</h3>{assessment?.reasons?.map((reason,index)=><p key={index}>{reason}</p>)}<p>{plan?.draft?.change_reason||'尚未形成调整后的草稿。'}</p>{plan?.draft?.title&&<p>拟交付：{plan.draft.title}</p>}</div>
    <div className="trust-story-card trust-uncertainty"><span className="trust-story-number">06 / 待核条件</span><h3>仍待核实的条件</h3>{assessment?.uncertainty?.length?<ul>{assessment.uncertainty.map((text,index)=><li key={index}>{text}</li>)}</ul>:<p>当前记录未列出额外条件；适用范围仍以本次任务为准。</p>}</div>
    <a className="button button-primary" href={`#/agent/${taskId}?report=${reportId}`}>返回任务查看或修改草稿</a>
  </section>
}
