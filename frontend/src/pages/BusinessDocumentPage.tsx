import { useEffect, useState } from 'react'
import { requestJson } from '../api/client'
import { downloadBusinessDocument } from '../components/execution/downloadBusinessDocument'
import { FeishuTaskAction } from '../components/execution/FeishuTaskAction'
import { EvidenceReader, evidenceLocation, safeSourceUrl, sourceHost, type EvidenceReading } from '../components/execution/EvidenceReader'
import { PageHeading, ErrorBar } from '../components/UI'
import './workspaces.css'
type Citation = { id: string; url?: string; excerpt?: string; locator?: unknown; kind: string }
type Document = { title: string; body: string; citations: Citation[]; scope: Record<string,string>; plan_revision: number }
type Saved = { id: string; execution_id: string; report_id: string; version: number; current_version:number; document: Document; content_hash: string; change_summary?:string }
type Version = {version:number;content_hash:string;change_summary?:string;created_at:string}
type FeishuHistory = {document_version:number;status:string;task_url?:string}
type BodyBlock = { id: string; heading?: string; text: string }
function bodyBlocks(body: string): BodyBlock[] {
  return body.replace(/\r\n?/g,'\n').split(/\n\s*\n/).filter(Boolean).map((paragraph,index)=>{
    const lines=paragraph.split('\n')
    const heading=/^(?:#{1,6}\s+|[一二三四五六七八九十]+[、．.]\s*|\d+[、．.]\s*)/.test(lines[0])
    return {id:`document-section-${index+1}`,heading:heading?lines[0].replace(/^#{1,6}\s*/,''):undefined,text:heading?lines.slice(1).join('\n'):paragraph}
  })
}
function focusSection(id:string) {
  const target=document.getElementById(id)
  target?.scrollIntoView({behavior:window.matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth',block:'start'})
  target?.focus({preventScroll:true})
}
export function BusinessDocumentPage({ id }: { id?: string }) {
  const execution = new URLSearchParams(window.location.search).get('execution')
  const [saved,setSaved] = useState<Saved | null>(null), [draft,setDraft] = useState<Document | null>(null)
  const [versions,setVersions]=useState<Version[]>([])
  const [feishuHistory,setFeishuHistory]=useState<FeishuHistory[]>([])
  const [error,setError] = useState(''), [busy,setBusy] = useState(false), [status,setStatus] = useState('')
  const [citation,setCitation] = useState<{index:number;item:Citation} | null>(null)
  useEffect(() => {
    let active=true; setError(''); setSaved(null); setDraft(null); setCitation(null)
    const load=id ? Promise.all([requestJson<Saved>('GET',`/business-documents/${id}`),requestJson<Version[]>('GET',`/business-documents/${id}/versions`),requestJson<FeishuHistory[]>('GET',`/business-documents/${id}/feishu-task-history`)]).then(([row,list,history])=>{if(active){setSaved(row);setDraft(row.document);setVersions(list);setFeishuHistory(history)}})
      : execution ? requestJson<{document:Document;status:string}>('GET',`/business-documents/authorized/${execution}`).then(row=>{if(active){setDraft(row.document);setStatus(row.status)}})
      : Promise.reject(new Error('请选择任务中的说明文档。'))
    load.catch(e=>{if(active)setError(e.message)})
    const timer=!id && execution ? setInterval(()=>{
      void requestJson<{document:Document;status:string}>('GET',`/business-documents/authorized/${execution}`)
        .then(row=>{if(active){setDraft(row.document);setStatus(row.status)}}).catch(e=>{if(active)setError(e.message)})
    },2000) : undefined
    return ()=>{active=false;clearInterval(timer)}
  },[id,execution])
  async function save() {
    setBusy(true);setError('')
    try { const row=await requestJson<Saved>('POST',`/business-documents/authorized/${execution}`,{body:{}}); window.location.hash=`/artifacts/${row.id}` }
    catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  async function download() {
    if(!saved)return
    try {
      await downloadBusinessDocument(saved.id, saved.document.title,saved.version)
    }catch(e){setError((e as Error).message)}
  }
  async function chooseVersion(version:number) {
    if(!id)return
    setError('')
    try {const row=await requestJson<Saved>('GET',`/business-documents/${id}?version=${version}`);setSaved(row);setDraft(row.document);setCitation(null)}
    catch(e){setError((e as Error).message)}
  }
  const blocks=draft?bodyBlocks(draft.body):[]
  const headings=blocks.filter(block=>block.heading)
  const citationReading:EvidenceReading|undefined=citation&&draft?{
    title:`依据 ${citation.index+1} · ${citation.item.kind==='media_review'?'媒体观察':'原文快照'}`,
    excerpt:citation.item.excerpt||'',
    context:'本说明文档保存时引用的材料。请结合正文所述用途和范围核对原文。',
    limit:'引用位置与摘录仅说明本次使用了哪些材料，不自动证明正文所有结论。',
    location:evidenceLocation(citation.item.locator),
    href:citation.item.kind==='media_review'&&saved?`#/media?report=${saved.report_id}&task=${saved.execution_id}&review=${citation.item.id}`:safeSourceUrl(citation.item.url),
    linkLabel:citation.item.kind==='media_review'?'查看关联媒体观察 →':'打开原始来源 ↗',
    metadata:[{label:'来源',value:citation.item.kind==='media_review'?'媒体核验记录':sourceHost(citation.item.url)}],
    locator:citation.item.locator,
  }:undefined
  return <div className="page independent-workspace"><PageHeading eyebrow="业务产物 / 说明文档" title={draft?.title || '说明文档'} description={saved ? `已保存 · 版本 ${saved.version}` : '待保存的授权版本：正文及依据已锁定。'}/><ErrorBar message={error}/>
    {saved ? <><div className="toolbar"><button className="button button-primary" onClick={download}>导出第 {saved.version} 版 Markdown</button><a className="button" href={`#/agent/${saved.execution_id}?report=${saved.report_id}`}>返回原任务并继续修改 →</a></div><nav className="document-version-switch" aria-label="文档版本">{versions.map(item=><button className="button" key={item.version} aria-current={saved.version===item.version?'page':undefined} onClick={()=>void chooseVersion(item.version)}>第 {item.version} 版{item.version===saved.current_version?' · 当前':''}<small>{item.change_summary||'已保存并回读'} · {item.content_hash.slice(0,10)}</small></button>)}</nav></> : draft && <button className="button button-primary" disabled={busy || status!=='running'} onClick={save}>保存说明文档</button>}
    {draft && <div className="document-reading-layout"><nav className="document-toc" aria-label="说明文档目录"><strong>文档目录</strong>{headings.map(block=><button key={block.id} onClick={()=>focusSection(block.id)}>{block.heading}</button>)}<button onClick={()=>focusSection('document-references')}>依据与定位 <span>{draft.citations.length}</span></button>{draft.citations.length>0&&<details className="document-toc-references"><summary>逐条依据</summary>{draft.citations.map((item,index)=><button key={`${item.id}-${index}`} onClick={()=>focusSection(`document-citation-${index+1}`)}>依据 {index+1} · {item.kind==='media_review'?'媒体观察':sourceHost(item.url)}</button>)}</details>}<button onClick={()=>focusSection('document-scope')}>适用范围</button></nav><article className="panel document-reader"><p className="document-version">授权草稿第 {draft.plan_revision} 版 · 文档交付不表示未知条件已满足</p>{blocks.map(block=>block.heading?<section key={block.id}><h2 id={block.id} tabIndex={-1}>{block.heading}</h2>{block.text&&<p>{block.text}</p>}</section>:<p key={block.id}>{block.text}</p>)}<section className="document-reference-section"><h2 id="document-references" tabIndex={-1}>依据与定位</h2><p>以下按保存时的顺序列出引用。选择一条可查看摘录、原始定位及关联观察。</p><ol className="document-citations">{draft.citations.map((item,index)=><li key={`${item.id}-${index}`} id={`document-citation-${index+1}`} tabIndex={-1}><button className="document-citation-card" onClick={()=>setCitation({index,item})}><span className="document-citation-number">{index+1}</span><span><strong>依据 {index+1} · {item.kind==='media_review'?'媒体观察':'原文快照'}</strong><small>{item.kind==='media_review'?'媒体核验记录':sourceHost(item.url)} · {evidenceLocation(item.locator)}</small><span className="document-citation-excerpt">{item.excerpt?.trim().slice(0,140)||'查看已保存的媒体观察与定位。'}</span></span><span aria-hidden="true">查看 →</span></button></li>)}</ol></section><section><h2 id="document-scope" tabIndex={-1}>适用范围</h2><dl>{Object.entries(draft.scope).map(([key,value])=><div key={key}><dt>{{time:'时间',region:'地区',account:'账号',version:'版本'}[key] || key}</dt><dd>{value==='unknown'?'尚未核实':value==='historical'?'历史表述':value}</dd></div>)}</dl></section></article></div>}
    {saved&&saved.version===saved.current_version&&<FeishuTaskAction documentId={saved.id}/>}
    {saved&&saved.version!==saved.current_version&&feishuHistory.filter(item=>item.document_version===saved.version).map(item=><div className="panel document-history-task" key={item.document_version}><strong>第 {item.document_version} 版关联的飞书任务</strong><p>{item.status==='verified'?'创建与回读已完成':'关联记录待复核'}；修订文档不会自动更新它。</p>{item.task_url&&<a className="button button-secondary" href={item.task_url} target="_blank" rel="noopener noreferrer">打开原飞书任务 ↗</a>}</div>)}
    {citationReading&&<EvidenceReader evidence={citationReading} onClose={()=>setCitation(null)}/>}
  </div>
}
