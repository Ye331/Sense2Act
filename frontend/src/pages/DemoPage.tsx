import { useEffect,useState } from 'react'
import { requestJson } from '../api/client'
import { PageHeading } from '../components/UI'
import { MediaReviewPanel } from '../components/execution/MediaReviewPanel'
import '../components/execution/execution.css'
interface Readiness { workers:{state:string;online:boolean;updated_at:string}[];media_workers:{online:boolean}[];cases:{id:string;investigation_id:string;title:string;checks:number}[];tasks:{id:string;status:string;last_error?:string}[] }
export function DemoPage(){
  const [data,setData]=useState<Readiness|null>(null),[error,setError]=useState(''),[selected,setSelected]=useState('')
  useEffect(()=>{let active=true;const load=()=>requestJson<Readiness>('GET','/demo/readiness').then(value=>{if(active){setData(value);setError('');setSelected(current=>current||value.cases[0]?.id||'')}}).catch(e=>{if(active)setError(e.message)})
    void load();const timer=setInterval(load,5000);return()=>{active=false;clearInterval(timer)}
  },[])
  const worker=data?.workers[0],ready=worker?.online&&['idle','executing'].includes(worker.state)
  const cases=data?.cases.filter(row=>/Apple|Amazon|GPU|Foundation|南通|WWDC|Just Walk/i.test(row.title))||[]
  const catalogue=[{match:/Amazon|Just Walk/i,title:'Amazon 门店与技术范围',focus:'区分门店调整与技术服务，拒绝范围外推。'},{match:/Apple|Foundation|WWDC/i,title:'Apple 设备端模型与可用性',focus:'保留历史表述，核对当前设备和账号条件。'},{match:/GPU|南通/i,title:'南通 GPU 采购条件核查',focus:'识别采购材料缺口，生成有完成条件的待办。'}].map(entry=>({...entry,report:cases.find(row=>entry.match.test(row.title))})).filter(entry=>entry.report)
  return <div className="page demo-page"><PageHeading eyebrow="从材料到可验证产物" title="演示工作台" description="沿真实调查、证据核验、授权执行与产物回读展示。每项结论保留来源、范围和未知状态。"/>
    {error&&<p role="alert">{error}</p>}
    <section className="demo-hero"><div><span className="section-kicker">演示路径</span><h2>查明依据，再执行任务</h2><p>01 选择调查　→　02 查看五维与媒体核验　→　03 下指令并授权　→　04 打开已回读产物</p></div><div className={`demo-readiness ${ready?'ready':''}`}><strong>{ready?'执行器在线':'执行器需要检查'}</strong><p>{worker?.state==='needs_review'?'上次执行结果待复核，请先查看任务记录。':ready?'当前账号已授权任务可被领取；云端登录仍需有效。':'请运行统一启动脚本，并在录制前检查云浏览器登录。'}</p>{worker&&<small>最近心跳：{new Date(worker.updated_at).toLocaleString('zh-CN')}</small>}</div></section>
    <div className="demo-cases">{catalogue.map(({report:row,title,focus})=>row&&<article className="panel" key={row.id}><span className="section-kicker">真实调查 · {row.checks} 项核验记录</span><h2>{title}</h2><p>{focus}</p><details><summary>原始报告标题</summary><p>{row.title}</p></details><a className="button button-primary" href={`#/reports/${row.investigation_id}`}>打开报告与任务</a><a className="text-link" href={`#/tasks/${row.investigation_id}`}>调查过程 →</a></article>)}</div>
    <section className="panel demo-guide"><h2>录制前检查</h2><p>成功案例展示真实产物；拒绝案例展开被反驳的用途；未知案例说明缺少哪些证据。视频对比中的“差异”不代表深伪鉴定。</p><p>正在执行的任务请等待回读。中断任务先检查是否已有事项，确认后再重新授权。</p></section>
    <p className="execution-notice">本机媒体处理：{data?.media_workers[0]?.online?'在线，可以提交视频':'未收到近期心跳，请运行统一启动脚本'}</p>
    <label className="field"><span>关联视频核验的调查报告</span><select value={selected} onChange={e=>setSelected(e.target.value)}>{data?.cases.map(row=><option value={row.id} key={row.id}>{row.title}</option>)}</select></label>
    {selected&&<MediaReviewPanel key={selected} reportId={selected}/>}
  </div>
}
