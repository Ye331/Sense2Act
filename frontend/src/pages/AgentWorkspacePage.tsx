import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { Report } from '../api/client'
import { ExecutionPanel } from '../components/execution/ExecutionPanel'
import { TrustPanel } from '../components/execution/TrustPanel'
import { MediaReviewPanel } from '../components/execution/MediaReviewPanel'
import { ErrorBar, PageHeading } from '../components/UI'
import { errorText } from '../services/investigations'
import './workspaces.css'
import { TaskTrustDetail } from '../components/execution/TaskTrustDetail'

type Kind = 'agent' | 'trust' | 'media'
const names = { agent: '我的 Agent', trust: '可信核验', media: '媒体核验' }
const descriptions = { agent: '从调查材料出发，提出目标、核对草稿并办理任务。', trust: '围绕当前用途，查看问题、证据及尚待确认的条件。', media: '比较待核材料与参考文件，定位画面和音轨差异。' }

export function AgentWorkspacePage({ kind, route, userName }: { kind: Kind; route: string; userName: string }) {
  const reportId = new URLSearchParams(route.split('?')[1] || '').get('report') || ''
  const taskId = kind==='agent' ? route.split('?')[0].split('/')[2] || '' : new URLSearchParams(route.split('?')[1] || '').get('task') || ''
  const [report, setReport] = useState<Report | null>(null)
  const [choices, setChoices] = useState<{ id: string; title: string }[]>([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    let active = true
    setLoading(true); setError(''); setReport(null)
    const load = reportId ? api.report(reportId).then(value => { if (active) setReport(value) })
      : api.reports({ page_size: 100 }).then(page => { if (active) setChoices(page.items) })
    load.catch(e => { if (active) setError(errorText(e)) }).finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [reportId])
  useEffect(() => {
    const showMedia = (event: Event) => {
      if (kind !== 'media' && reportId) window.location.hash = `/media?report=${encodeURIComponent(reportId)}&review=${encodeURIComponent((event as CustomEvent<string>).detail)}&task=${encodeURIComponent(taskId)}`
    }
    window.addEventListener('sense2act:show-media', showMedia)
    return () => window.removeEventListener('sense2act:show-media', showMedia)
  }, [kind, reportId, taskId])
  return <div className={`page independent-workspace ${kind === 'agent' ? 'agent-workspace' : ''}`}>
    <PageHeading eyebrow="调查之后 / 工作区" title={names[kind]} description={descriptions[kind]}/>
    <ErrorBar message={error}/>
    {loading ? <p role="status">正在读取关联材料…</p> : report ? <>
      <div className="workspace-context"><div><small>关联调查报告</small><strong title={report.title}>{report.title}</strong></div><a className="button button-secondary" href={`#/reports/${report.investigation_id}`}>返回报告</a><a href={`#/${kind}`}>切换材料</a></div>
      <nav className="workspace-tabs" aria-label="关联工作区">{(Object.keys(names) as Kind[]).map(key => <a key={key} aria-current={key === kind ? 'page' : undefined} href={`#/${key}${key==='agent' && taskId ? '/'+taskId : ''}?report=${encodeURIComponent(report.id)}${taskId ? '&task='+taskId : ''}`}>{names[key]}</a>)}</nav>
      {kind === 'agent' ? <ExecutionPanel key={report.id} reportId={report.id} userName={userName} standalone/> : kind === 'trust' ? taskId ? <><TaskTrustDetail taskId={taskId} reportId={report.id}/><details className="workspace-background"><summary>查看报告材料与其他用途的核验记录</summary><TrustPanel key={report.id} reportId={report.id}/></details></> : <TrustPanel key={report.id} reportId={report.id}/> : <MediaReviewPanel key={report.id} reportId={report.id}/>}
    </> : !error && <section className="panel workspace-picker"><h2>选择本次使用的调查材料</h2><p>工作区沿用所选报告的证据与权限。</p>{choices.map(item => <a key={item.id} href={`#/${kind}?report=${encodeURIComponent(item.id)}`}>{item.title}<span>进入 →</span></a>)}{!choices.length && <a className="button" href="#/tasks">先发起调查</a>}</section>}
  </div>
}
