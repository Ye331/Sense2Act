import { useEffect,useState } from 'react'
import { requestJson } from '../api/client'
import { PageHeading } from '../components/UI'
import { BaseSelect } from '../components/BaseSelect'
import '../components/execution/execution.css'
interface Readiness { run_mode?:string;planning_available?:boolean;document_worker_online?:boolean;workers:{state:string;online:boolean;updated_at:string}[];media_workers:{online:boolean}[];cases:{id:string;investigation_id:string;title:string;checks:number}[];tasks:{id:string;status:string;last_error?:string}[] }
export function DemoPage(){
  const [data,setData]=useState<Readiness|null>(null),[error,setError]=useState(''),[selected,setSelected]=useState('')
  useEffect(()=>{let active=true;const load=()=>requestJson<Readiness>('GET','/demo/readiness').then(value=>{if(active){setData(value);setError('');setSelected(current=>current||value.cases[0]?.id||'')}}).catch(e=>{if(active)setError(e.message)})
    void load();const timer=setInterval(load,5000);return()=>{active=false;clearInterval(timer)}
  },[])
  const worker=data?.workers[0],ready=worker?.online&&['idle','executing'].includes(worker.state)
  const archive=data?.run_mode==='archive',local=data?.run_mode==='interactive'
  const cases=data?.cases.filter(row=>/Apple|Amazon|GPU|Foundation|南通|WWDC|Just Walk/i.test(row.title))||[]
  const catalogue=[{match:/Amazon|Just Walk/i,title:'Amazon 门店与技术范围',focus:'区分门店调整与技术服务，拒绝范围外推。'},{match:/Apple|Foundation|WWDC/i,title:'Apple 设备端模型与可用性',focus:'保留历史表述，核对当前设备和账号条件。'},{match:/GPU|南通/i,title:'南通 GPU 采购条件核查',focus:'识别采购材料缺口，交付条件核查说明，保留缺失章节。'}].map(entry=>({...entry,report:cases.find(row=>entry.match.test(row.title))})).filter(entry=>entry.report)
  return <div className="page demo-page"><PageHeading eyebrow="从材料到可验证产物" title="演示工作台" description="沿真实调查、证据核验、授权执行与产物回读展示。每项结论保留来源、范围和未知状态。"/>
    {error&&<p role="alert">{error}</p>}
    <section className="demo-hero"><div><span className="section-kicker">演示路径</span><h2>查明依据，再执行任务</h2><p>01 选择调查　→　02 查看核验过程与媒体观察　→　03 下指令并授权　→　04 打开已回读产物</p></div><div className={`demo-readiness ${ready||archive||local&&data?.planning_available?'ready':''}`}><strong>{archive?'已保存成果可查看':local?(data?.planning_available?'本机调查与规划已启动':'本机规划正在连接'):ready?'任务执行服务可用':'任务办理暂不可用'}</strong><p>{archive?'可阅读调查、核验记录与说明文档。':local?(data?.document_worker_online?'本机可从调查办理到说明文档回读；外部业务系统操作需单独配置。':'可先查看已保存成果。'):worker?.state==='needs_review'?'有任务需要复核，请在我的 Agent 查看。':ready?'已授权任务可进入执行流程。':'请稍后重试。'}</p></div></section>
    <div className="demo-cases">{catalogue.map(({report:row,title,focus})=>row&&<article className="panel" key={row.id}><span className="section-kicker">真实调查 · {row.checks} 项核验记录</span><h2>{title}</h2><p>{focus}</p><details><summary>原始报告标题</summary><p>{row.title}</p></details><a className="button button-primary" href={`#/reports/${row.investigation_id}`}>打开调查报告</a><a className="text-link" href={`#/tasks/${row.investigation_id}`}>调查过程 →</a></article>)}</div>
    {!archive&&data?.media_workers[0]?.online&&<p className="execution-notice">媒体处理可用</p>}
    <label className="field"><span>选择演示报告</span><BaseSelect value={selected} onChange={setSelected} label="选择演示报告" options={(data?.cases ?? []).map(row=>({value:row.id,label:row.title}))} /></label>
    {selected&&<div className="workspace-tabs"><a className="button" href={`#/agent?report=${selected}`}>进入我的 Agent</a><a className="button" href={`#/trust?report=${selected}`}>进入可信核验</a><a className="button" href={`#/media?report=${selected}`}>进入媒体核验</a></div>}
  </div>
}
