import { useEffect, useState } from 'react'
import { MediaEvidenceViewer } from './MediaEvidenceViewer'
import { requestJson, session } from '../../api/client'
interface Review { id: string; title: string; result_json: string }
interface Job { id: string; title: string; state: string; error?: string; result_id?:string }
interface Result { sample_kind?: string; controlled_transformation?: string; scope?: {original_start_seconds?:number;original_end_seconds?:number}; audio_waveforms?: {candidate?: {duration_seconds:number;bin_seconds:number;peaks:number[]}|null;reference?: {duration_seconds:number;bin_seconds:number;peaks:number[]}|null}; decision: string; deepfake_detection: string; checked_at?:string; method?:{tool:string;tool_version?:string;frame_interval_seconds?:number;audio_window_seconds?:number}; uncertainty?:string[]; audio_track_presence_changed?:boolean; candidate_metadata?:{duration_seconds:number}; reference_metadata?:{duration_seconds:number}; candidate_sha256: string; reference_sha256?: string; usage_conditions: string[]; five_dimensions?:Record<string,{status:string;reason:string}>; frame_differences: { start_seconds: number; end_seconds: number }[]; audio_differences: { start_seconds: number; end_seconds: number }[]; previews: { seconds: number; candidate?: string; reference?: string }[]; sample_preview?: string }
const decisions: Record<string,string> = { reference_match: '与参考文件逐字节一致', difference_found: '发现差异，需复核', unknown: '依据不足，保持未知' }
const states: Record<string,string> = { queued:'等待本机媒体处理', running:'正在提取画面与音轨',completed:'核验记录已生成',failed:'本次文件未能处理' }
const safeImage = (value?: string) => value?.startsWith('data:image/jpeg;base64,') ? value : undefined
function isControlledTest(row: Review): boolean { try { return String(JSON.parse(row.result_json).sample_kind||'').startsWith('controlled_') } catch { return false } }
function previewCount(row: Review): number { try { const result:Result=JSON.parse(row.result_json); return result.previews?.length || (safeImage(result.sample_preview)?1:0) } catch { return 0 } }
export function MediaReviewPanel({ reportId }: { reportId: string }) {
  const [rows,setRows]=useState<Review[]>([]),[jobs,setJobs]=useState<Job[]>([]),[error,setError]=useState(''),[busy,setBusy]=useState(false)
  const [loading,setLoading]=useState(true)
  const [candidate,setCandidate]=useState<File|null>(null),[reference,setReference]=useState<File|null>(null),[title,setTitle]=useState('参考视频一致性核验')
  const [controlledTest,setControlledTest]=useState(false)
  const [showAll,setShowAll]=useState(false)
  const [materialGroup,setMaterialGroup]=useState('source')
  const [submittedJob,setSubmittedJob]=useState('')
  useEffect(()=>{
    let timer:ReturnType<typeof setTimeout>|undefined
    const reveal=(event:Event)=>{
      const id=(event as CustomEvent<string>).detail
      if(!rows.some(row=>row.id===id))return
      setShowAll(true)
      setMaterialGroup('all')
      timer=setTimeout(()=>document.getElementById('media-'+id)?.scrollIntoView({behavior:'smooth',block:'start'}),0)
    }
    window.addEventListener('sense2act:show-media',reveal)
    const selected = new URLSearchParams(window.location.hash.split('?')[1] || '').get('review')
    if (selected) reveal(new CustomEvent('sense2act:show-media', {detail:selected}))
    return()=>{window.removeEventListener('sense2act:show-media',reveal);clearTimeout(timer)}
  },[rows])
  useEffect(()=>{ let active=true
    setRows([]);setJobs([]);setShowAll(false);setError('');setSubmittedJob('');setMaterialGroup('source');setLoading(true)
    const load=()=>Promise.all([requestJson<Review[]>('GET',`/reports/${reportId}/media-reviews`),requestJson<Job[]>('GET',`/reports/${reportId}/media-jobs`)])
      .then(([reviews,tasks])=>{if(active){setRows(reviews);setJobs(tasks);setLoading(false)}}).catch(e=>{if(active){setError(e.message);setLoading(false)}})
    void load();const timer=setInterval(load,4000);return()=>{active=false;clearInterval(timer)}
  },[reportId])
  async function submit() {
    if(!candidate)return
    setBusy(true);setError('')
    try {
      if([candidate,reference].some(file=>file && file.size>10*1024*1024))throw new Error('单个文件不能超过 10 MiB')
      if([candidate,reference].some(file=>file && !/\.(mp4|mov|webm|mkv|avi)$/i.test(file.name)))throw new Error('请选择 MP4、MOV、WebM、MKV 或 AVI 视频文件')
      const form=new FormData();form.append('candidate',candidate);if(reference)form.append('reference',reference);form.append('title',title);form.append('sample_kind',controlledTest?'controlled_test':'source_clip')
      const response=await fetch(`/api/v1/reports/${reportId}/media-jobs`,{method:'POST',headers:{Authorization:`Bearer ${session.token()}`},body:form})
      const result=await response.json();if(!response.ok || result.code!==0)throw new Error(result.message||'提交失败')
      setSubmittedJob(result.data?.id||result.id||'')
      setJobs(await requestJson<Job[]>('GET',`/reports/${reportId}/media-jobs`))
    } catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  const filteredRows=rows.filter(row=>materialGroup==='all'||(materialGroup==='test'?isControlledTest(row):!isControlledTest(row)))
  const multiPreview=rows.find(row=>isControlledTest(row)&&previewCount(row)>1)
  return <section className="panel media-panel"><div className="panel-heading"><div><span className="section-kicker">画面 · 音轨 · 参考来源</span><h2>视频参考一致性核验</h2></div></div>
    <p>提交不超过 30 秒、每个文件不超过 10 MiB 的本地视频。系统每 0.5 秒比对画面、按秒比对音轨；差异需结合转码、剪辑和参考来源复核。</p>
    <details className="media-upload"><summary>提交视频进行核验</summary><label className="field"><span>核验标题</span><input value={title} onChange={e=>setTitle(e.target.value)} maxLength={200}/></label>
      <div className="media-pair"><label className="field"><span>待核视频</span><input type="file" accept="video/*,.mkv,.avi" onChange={e=>setCandidate(e.target.files?.[0]||null)}/></label><label className="field"><span>参考视频（可选）</span><input type="file" accept="video/*,.mkv,.avi" onChange={e=>setReference(e.target.files?.[0]||null)}/></label></div>
      <label className="media-test-option"><input type="checkbox" checked={controlledTest} onChange={e=>setControlledTest(e.target.checked)}/>这是受控测试素材，在结果中单独展示</label>
      <p>参考文件应由你确认来源；无参考时只提取材料信息，判定保持未知。处理结束后服务器清除上传文件，仅保留摘要、抽样图和核验记录。</p><button className="button button-primary" disabled={busy||!candidate||!title.trim()} onClick={submit}>{busy?'正在提交…':'开始核验'}</button></details>
    {error&&<p role="alert">{error}</p>}
    {jobs.filter(job=>job.state==='queued'||job.state==='running'||(job.state==='failed'&&job.id===submittedJob)).map(job=><p key={job.id} className="execution-notice">{job.title} · {states[job.state]||job.state}{job.state==='failed'&&<>：{job.error||'请重新选择文件提交。'} <button className="plan-link" onClick={()=>document.querySelector('.media-upload')?.scrollIntoView({behavior:'smooth'})}>重新选择文件 →</button></>}</p>)}
    <nav className="workspace-tabs dimension-tabs" aria-label="素材类别">{[['source','来源片段与其他提交'],['test','标注测试素材'],['all','全部材料']].map(([key,label])=><button className="button" key={key} aria-pressed={materialGroup===key} onClick={()=>{setMaterialGroup(key);setShowAll(false)}}>{label}</button>)}</nav>
    {materialGroup==='source'&&multiPreview&&<aside className="media-preview-discovery"><div><strong>查看可切换的画面预览</strong><p>本报告另有一条受控测试记录，保存了 {previewCount(multiPreview)} 个画面时间点：{multiPreview.title}</p></div><button className="button button-secondary" onClick={()=>{setMaterialGroup('test');setShowAll(true);setTimeout(()=>document.getElementById('media-'+multiPreview.id)?.scrollIntoView({behavior:'smooth',block:'start'}),0)}}>打开多时间点记录 →</button></aside>}
    {loading?<p role="status" className="execution-empty">正在读取视频核验记录…</p>:!filteredRows.length&&<p className="execution-empty">当前类别暂无可查看的视频核验结果。</p>}
    {filteredRows.length>4&&<button className="button button-secondary" onClick={()=>setShowAll(!showAll)}>{showAll?'只看最近四条':`查看全部 ${filteredRows.length} 条核验记录`}</button>}
    {(showAll?filteredRows:filteredRows.slice(0,4)).map(row=>{let data:Result;try{data=JSON.parse(row.result_json)}catch{return <p key={row.id}>核验记录无法解析</p>}
      const test=String(data.sample_kind||'').startsWith('controlled_')
      return <article className="media-result" key={row.id} id={`media-${row.id}`}><div className="media-result-heading"><div><span className="section-kicker">参考核验记录</span><h3>{row.title}</h3></div>{test&&<span className="execution-badge">标注测试素材</span>}</div>{test&&<p className="execution-notice">受控变换：{data.controlled_transformation || '以提交记录为准；不作为自然发生的外部事实。'}</p>}{data.scope?.original_start_seconds!==undefined&&<p>对应原视频 {data.scope.original_start_seconds}–{data.scope.original_end_seconds} 秒；以下时间为片段内相对位置。</p>}<div className="media-result-summary"><span className="trust-record-label">本次观察</span><strong>{decisions[data.decision]||'依据不足，保持未知'}</strong><small>结果只适用于本次文件及给定参考的比较范围。</small></div>
        <p className="media-result-meta">{data.reference_sha256 ? <>画面差异 {data.frame_differences.length} 处 · 音轨差异 {data.audio_differences.length} 段</> : "本次只有待核文件，以下为抽样记录。"}{data.audio_track_presence_changed && ' · 音轨有无不一致，需复核'}{data.candidate_metadata && <> · 待核 {data.candidate_metadata.duration_seconds.toFixed(2)} 秒{data.reference_metadata && ` · 参考 ${data.reference_metadata.duration_seconds.toFixed(2)} 秒`}</>}</p>
        <MediaEvidenceViewer previews={data.previews.length ? data.previews : safeImage(data.sample_preview) ? [{seconds:0,candidate:data.sample_preview}] : []} waveforms={data.audio_waveforms} frameDifferences={data.frame_differences} audioDifferences={data.audio_differences} candidateDuration={data.candidate_metadata?.duration_seconds} referenceDuration={data.reference_metadata?.duration_seconds} hasReference={Boolean(data.reference_sha256)} frameInterval={data.method?.frame_interval_seconds} audioWindow={data.method?.audio_window_seconds}/>
        <details><summary>查看定位、摘要与使用条件</summary><p className="execution-reference">核验编号：{row.id}{jobs.find(job=>job.result_id===row.id)&&<><br/>媒体任务：{jobs.find(job=>job.result_id===row.id)?.id}</>}</p>{data.checked_at&&<p>核验时间：{new Date(data.checked_at).toLocaleString('zh-CN')}</p>}{data.method&&<p>方法：{data.method.tool}{data.method.tool_version&&` · ${data.method.tool_version}`}</p>}<p>画面：{data.frame_differences.map(r=>`${r.start_seconds}–${r.end_seconds}s`).join('、')||'没有已定位差异'}</p><p>音轨：{data.audio_differences.map(r=>`${r.start_seconds}–${r.end_seconds}s`).join('、')||'没有已定位差异'}</p><p className="execution-reference">待核 SHA-256：{data.candidate_sha256}<br/>参考 SHA-256：{data.reference_sha256||'未提供'}</p>{data.uncertainty&&<p>不确定性：{data.uncertainty.filter(text=>! /专业|深伪|换脸|合成声音/.test(text)).join('；')}</p>}<ul>{data.usage_conditions.filter(text=>! /专业|深伪|换脸|合成声音/.test(text)).map(text=><li key={text}>{text}</li>)}</ul></details>
      </article>})}
  </section>
}
