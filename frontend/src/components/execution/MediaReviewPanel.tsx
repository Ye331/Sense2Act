import { useEffect, useState } from 'react'
import { requestJson, session } from '../../api/client'
interface Review { id: string; title: string; result_json: string }
interface Job { id: string; title: string; state: string; error?: string; result_id?:string }
interface Result { decision: string; deepfake_detection: string; checked_at?:string; method?:{tool:string;tool_version?:string}; uncertainty?:string[]; audio_track_presence_changed?:boolean; candidate_metadata?:{duration_seconds:number}; reference_metadata?:{duration_seconds:number}; candidate_sha256: string; reference_sha256?: string; usage_conditions: string[]; five_dimensions?:Record<string,{status:string;reason:string}>; frame_differences: { start_seconds: number; end_seconds: number }[]; audio_differences: { start_seconds: number; end_seconds: number }[]; previews: { seconds: number; candidate?: string; reference?: string }[]; sample_preview?: string }
const dimensionNames:Record<string,string>={content_authenticity:'内容真实性',factual_accuracy:'事实真实性',context_consistency:'语境一致性',source_reliability:'来源可靠性',evidence_sufficiency:'一致性证据充分性'}
const dimensionStates:Record<string,string>={not_checked:'未检查',inconclusive:'未知',supported:'支持所列用途',refuted:'一致前提不成立'}
const decisions: Record<string,string> = { reference_match: '与参考文件逐字节一致', difference_found: '发现差异，需复核', unknown: '依据不足，保持未知' }
const states: Record<string,string> = { queued:'等待本机媒体处理', running:'正在提取画面与音轨',completed:'核验记录已生成',failed:'处理失败，结果未知' }
const safeImage = (value?: string) => value?.startsWith('data:image/jpeg;base64,') ? value : undefined
export function MediaReviewPanel({ reportId }: { reportId: string }) {
  const [rows,setRows]=useState<Review[]>([]),[jobs,setJobs]=useState<Job[]>([]),[error,setError]=useState(''),[busy,setBusy]=useState(false)
  const [candidate,setCandidate]=useState<File|null>(null),[reference,setReference]=useState<File|null>(null),[title,setTitle]=useState('参考视频一致性核验')
  const [showAll,setShowAll]=useState(false)
  useEffect(()=>{
    let timer:ReturnType<typeof setTimeout>|undefined
    const reveal=(event:Event)=>{
      const id=(event as CustomEvent<string>).detail
      if(!rows.some(row=>row.id===id))return
      setShowAll(true)
      timer=setTimeout(()=>document.getElementById('media-'+id)?.scrollIntoView({behavior:'smooth',block:'start'}),0)
    }
    window.addEventListener('sense2act:show-media',reveal)
    return()=>{window.removeEventListener('sense2act:show-media',reveal);clearTimeout(timer)}
  },[rows])
  useEffect(()=>{ let active=true
    setRows([]);setJobs([]);setShowAll(false);setError('')
    const load=()=>Promise.all([requestJson<Review[]>('GET',`/reports/${reportId}/media-reviews`),requestJson<Job[]>('GET',`/reports/${reportId}/media-jobs`)])
      .then(([reviews,tasks])=>{if(active){setRows(reviews);setJobs(tasks)}}).catch(e=>{if(active)setError(e.message)})
    void load();const timer=setInterval(load,4000);return()=>{active=false;clearInterval(timer)}
  },[reportId])
  async function submit() {
    if(!candidate)return
    setBusy(true);setError('')
    try {
      if([candidate,reference].some(file=>file && file.size>10*1024*1024))throw new Error('单个文件不能超过 10 MiB')
      const form=new FormData();form.append('candidate',candidate);if(reference)form.append('reference',reference);form.append('title',title)
      const response=await fetch(`/api/v1/reports/${reportId}/media-jobs`,{method:'POST',headers:{Authorization:`Bearer ${session.token()}`},body:form})
      const result=await response.json();if(!response.ok || result.code!==0)throw new Error(result.message||'提交失败')
      setJobs(await requestJson<Job[]>('GET',`/reports/${reportId}/media-jobs`))
    } catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  return <section className="panel media-panel"><div className="panel-heading"><div><span className="section-kicker">画面 · 音轨 · 参考来源</span><h2>视频参考一致性核验</h2></div><span className="execution-badge state-unknown">深伪检测未接通</span></div>
    <p>提交不超过 30 秒、每个文件不超过 10 MiB 的本地视频。系统每 0.5 秒比对画面、按秒比对音轨；差异需结合转码、剪辑和参考来源复核。换脸与合成声音鉴伪保持未检查。</p>
    <details className="media-upload"><summary>提交视频进行核验</summary><label className="field"><span>核验标题</span><input value={title} onChange={e=>setTitle(e.target.value)} maxLength={200}/></label>
      <div className="media-pair"><label className="field"><span>待核视频</span><input type="file" accept="video/*" onChange={e=>setCandidate(e.target.files?.[0]||null)}/></label><label className="field"><span>参考视频（可选）</span><input type="file" accept="video/*" onChange={e=>setReference(e.target.files?.[0]||null)}/></label></div>
      <p>参考文件应由你确认来源；无参考时只提取材料信息，判定保持未知。处理结束后服务器清除上传文件，仅保留摘要、抽样图和核验记录。</p><button className="button button-primary" disabled={busy||!candidate||!title.trim()} onClick={submit}>{busy?'正在提交…':'开始核验'}</button></details>
    {error&&<p role="alert">{error}</p>}
    {jobs.filter(job=>job.state!=='completed').map(job=><p key={job.id} className="execution-notice">{job.title} · {states[job.state]||job.state}{job.error&&`：${job.error}`}</p>)}
    {!rows.length&&<p className="execution-empty">尚无视频文件核验结果。字幕定位与视频文件核验分别记录。</p>}
    {rows.length>4&&<button className="button button-secondary" onClick={()=>setShowAll(!showAll)}>{showAll?'只看最近四条':`查看全部 ${rows.length} 条核验记录`}</button>}
    {(showAll?rows:rows.slice(0,4)).map(row=>{let data:Result;try{data=JSON.parse(row.result_json)}catch{return <p key={row.id}>核验记录无法解析</p>}
      return <article className="media-result" key={row.id} id={`media-${row.id}`}><h3>{row.title}</h3><strong className={`execution-badge state-${data.decision==='reference_match'?'eligible':'unknown'}`}>{decisions[data.decision]||'未知'}</strong>
        <p>画面差异 {data.frame_differences.length} 处 · 音轨差异 {data.audio_differences.length} 段 · 深伪鉴定：未检查</p>
        {data.audio_track_presence_changed&&<p>两份视频的音轨有无不一致，需复核。</p>}
        {data.candidate_metadata&&<p>待核时长 {data.candidate_metadata.duration_seconds.toFixed(2)} 秒{data.reference_metadata&&` · 参考时长 ${data.reference_metadata.duration_seconds.toFixed(2)} 秒`}</p>}
        {data.five_dimensions&&<div className="media-dimensions">{Object.entries(data.five_dimensions).map(([name,value])=><span key={name} title={value.reason}>{dimensionNames[name]||name}：{dimensionStates[value.status]||'未知'}</span>)}</div>}
        {data.previews.map((preview,i)=><div key={i}><p>片段内定位：{preview.seconds} 秒</p><div className="media-pair"><figure>{safeImage(preview.reference)&&<img src={safeImage(preview.reference)} alt={`参考画面 ${preview.seconds} 秒`}/>}<figcaption>参考画面</figcaption></figure><figure>{safeImage(preview.candidate)&&<img src={safeImage(preview.candidate)} alt={`待核画面 ${preview.seconds} 秒`}/>}<figcaption>待核画面</figcaption></figure></div></div>)}
        {!data.previews.length&&safeImage(data.sample_preview)&&<img className="media-sample" src={safeImage(data.sample_preview)} alt="待核视频抽样画面"/>}
        <details><summary>查看定位、摘要与使用条件</summary><p className="execution-reference">核验编号：{row.id}{jobs.find(job=>job.result_id===row.id)&&<><br/>媒体任务：{jobs.find(job=>job.result_id===row.id)?.id}</>}</p>{data.checked_at&&<p>核验时间：{new Date(data.checked_at).toLocaleString('zh-CN')}</p>}{data.method&&<p>方法：{data.method.tool}{data.method.tool_version&&` · ${data.method.tool_version}`}</p>}<p>画面：{data.frame_differences.map(r=>`${r.start_seconds}–${r.end_seconds}s`).join('、')||'没有已定位差异'}</p><p>音轨：{data.audio_differences.map(r=>`${r.start_seconds}–${r.end_seconds}s`).join('、')||'没有已定位差异'}</p><p className="execution-reference">待核 SHA-256：{data.candidate_sha256}<br/>参考 SHA-256：{data.reference_sha256||'未提供'}</p>{data.uncertainty&&<p>不确定性：{data.uncertainty.join('；')}</p>}<ul>{data.usage_conditions.map(text=><li key={text}>{text}</li>)}</ul></details>
      </article>})}
  </section>
}
