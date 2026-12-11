import { useEffect, useState } from 'react'
import { requestJson } from '../../api/client'
import type { Report } from '../../api/client'
import { EvidenceReader, evidenceLocation, safeSourceUrl, sourceHost } from './EvidenceReader'
import { Tabs } from '@base-ui/react/tabs'

interface Check { id: string; claim_id: string; dimension: string; status: string; reason: string; method: string; evidence_json: string; intended_use: string; action_type: string; scope_json: string; checked_at: string; specialist_validated: boolean }
interface LocatedEvidence { id: string; source_url: string; source_role: string; lineage_root: string; locator_json: string; excerpt: string; retrieved_at: string }
interface TaskClaim { id: string; text: string; intended_use: string; action_type: string; scope_json: string; origin: string }
const names: Record<string, string> = {
  content_authenticity: '内容真实性', factual_accuracy: '事实真实性',
  context_consistency: '语境一致性', source_reliability: '来源可靠性',
  evidence_sufficiency: '证据充分性',
}
const dimensionKeys = Object.keys(names)
const scopeNames: Record<string, string> = { product: '产品', time: '时间', region: '地区', account: '账号', publisher: '发布者', as_of: '截至', subject: '范围' }
const scopeValues: Record<string, string> = { not_specified: '未指定', unknown: '未知', specific_user_unknown: '当前用户未核实' }
function scopeText(value: string): string {
  return Object.entries(parse<Record<string, unknown>>(value, {})).filter(([,item])=>item!==null && item!=='' && item!=='not_specified' && item!=='not_applicable').map(([key, item]) =>
    `${scopeNames[key] || key}：${scopeValues[String(item)] || String(item)}`).join(' · ')
}
function parse<T>(value: string, fallback: T): T {
  try { return JSON.parse(value) as T } catch { return fallback }
}
function location(evidence: LocatedEvidence): string {
  const value = parse<Record<string, unknown>>(evidence.locator_json, {})
  if (value.kind === 'video' && typeof value.start_ms === 'number')
    return `视频 ${Math.floor(value.start_ms / 1000)}–${Math.floor(Number(value.end_ms) / 1000)} 秒`
  if (value.kind === 'pdf') return `PDF 第 ${value.page} 页`
  if (value.kind === 'web') return `网页位置 ${String(value.selector || '')}`
  return '位置未识别'
}

/** Shows the trusted check registry, including explicit gaps and source locations. */
export function TrustPanel({ reportId }: { reportId: string }) {
  const [dimension,setDimension] = useState('evidence_sufficiency')
  const [report, setReport] = useState<Report | null>(null)
  const [checks, setChecks] = useState<Check[]>([])
  const [evidences, setEvidences] = useState<LocatedEvidence[]>([])
  const [taskClaims, setTaskClaims] = useState<TaskClaim[]>([])
  const [, setDecisions] = useState<Record<string,string>>({})
  const [error, setError] = useState('')
  const [reading, setReading] = useState('')
  const [activeClaimId, setActiveClaimId] = useState('')
  useEffect(() => {
    let active = true
    void Promise.all([
      requestJson<Report>('GET', `/reports/${encodeURIComponent(reportId)}`),
      requestJson<Check[]>('GET', `/reports/${encodeURIComponent(reportId)}/trust-checks`),
      requestJson<{evidences:LocatedEvidence[]}>('GET', `/reports/${encodeURIComponent(reportId)}/task-sources`).then(value=>value.evidences),
      requestJson<TaskClaim[]>('GET', `/reports/${encodeURIComponent(reportId)}/trust-claims`),
    ]).then(async ([nextReport, nextChecks, nextEvidences, nextTaskClaims]) => {
      if (active) { setReport(nextReport); setChecks(nextChecks); setEvidences(nextEvidences); setTaskClaims(nextTaskClaims) }
      const assessed = await Promise.all(nextTaskClaims.map(async claim => {
        const result = await requestJson<{ decision: string }>('POST',
          `/reports/${encodeURIComponent(reportId)}/trust-assessment`, {
            body: { intended_use: claim.intended_use, action_type: claim.action_type,
              scope: parse<Record<string,unknown>>(claim.scope_json, {}) },
          })
        return [claim.id, result.decision] as const
      }))
      if (active) setDecisions(Object.fromEntries(assessed))
    }).catch(failure => { if (active) setError((failure as Error).message) })
    return () => { active = false }
  }, [reportId])
  const located = new Map(evidences.map(evidence => [evidence.id, evidence]))
  const checkedClaims = new Set(checks.map(check => check.claim_id))
  const renderEvidence = (ev:LocatedEvidence, context:string, key:string) => <div className="trust-citation-entry" key={key}>
    <button className="trust-citation-choice" aria-expanded={reading===key} onClick={()=>setReading(reading===key?'':key)}>
      <strong>{sourceHost(ev.source_url)} · 来源摘录</strong><small>{evidenceLocation(parse(ev.locator_json,{}))}</small>
      <span className="citation-purpose">{context}</span><span className="citation-preview">{ev.excerpt.slice(0,120)}{ev.excerpt.length>120?'…':''}</span><em>阅读完整依据 →</em>
    </button>
    {reading===key&&<EvidenceReader onClose={()=>setReading('')} evidence={{title:sourceHost(ev.source_url),context,excerpt:ev.excerpt,location:location(ev),locator:parse(ev.locator_json,{}),href:safeSourceUrl(ev.source_url),
      limit:'本条引用用于对照上列检查问题和记录。其支持程度仅限已登记的用途与范围，同源材料不能按条数当作独立来源。',
      metadata:[{label:'登记来源关系',value:ev.lineage_root||'未登记'},...(ev.retrieved_at?[{label:'采集时间',value:new Date(ev.retrieved_at).toLocaleString('zh-CN')}]:[])]}}/>}
  </div>
  return <section className="panel report-section trust-panel" aria-label="任务相关可信核验">
    <div className="panel-heading"><h2>任务相关可信核验</h2></div>
    {error && <p role="alert">核验记录读取失败：{error}</p>}
    <p>按本次用途分别查看五维依据。官方出处与材料能否支持结论分别判断；未检查和未知状态保留。</p>
    {report && <p>报告声明 {report.claims.length} 条，待核声明 {taskClaims.length} 条（含自动核验基线 {taskClaims.filter(c=>c.origin==='automatic_review').length} 条）；已有检查 {checkedClaims.size} 条。自动基线只检查关联与缺口，不替代独立事实复核。</p>}
    {!checks.length && <p className="trust-empty">本次材料尚无可展示的维度检查记录。需要核实的条件以任务核验页和原始记录为准。</p>}
    {(() => {
      const baseline = taskClaims.filter(c => c.origin === 'automatic_review')
      const claims = [...(report?.claims ?? []).filter(claim => checkedClaims.has(claim.id)), ...taskClaims.filter(c => c.origin !== 'automatic_review')]
      const active = claims.find(c => c.id === activeClaimId) || claims[0]
      const label = (c: any) => 'origin' in c ? '本次需要核实的问题' : '报告声明'
      const tagClass = (c: any) => 'origin' in c ? 'tag-task' : 'tag-report'
      const detail = (c: { id: string; text: string; origin?: string }) => {
        const claimChecks = checks.filter(check => check.claim_id === c.id)
        return <article className="trust-claim"><header className="trust-claim-title"><span className={`trust-claim-tag ${tagClass(c)}`}>{label(c)}</span><p className="trust-claim-text">{c.text}</p></header>
          <Tabs.Root value={dimension} onValueChange={(v)=>{setDimension(String(v));setReading('')}}><Tabs.List className="workspace-tabs dimension-tabs" aria-label="核验维度">{dimensionKeys.map(key=><Tabs.Tab key={key} value={key} className="button">{names[key]}</Tabs.Tab>)}</Tabs.List></Tabs.Root>
          <dl className="trust-dimensions">{dimensionKeys.filter(key=>key===dimension).map(key => {
            const rows = claimChecks.filter(check => check.dimension === key)
            const state = key === 'content_authenticity' && rows.some(row => !row.specialist_validated)
              ? 'not_checked' : rows.length === 0 ? 'not_checked'
                : new Set(rows.map(row => row.status)).size === 1 ? rows[0].status : 'inconclusive'
            return <div key={key} className={`trust-dimension state-${state}`}><dt>{names[key]}检查内容</dt>
              <dd>{rows.length ? rows.map(row => <div key={row.id} className="trust-check-record">
                <span className="trust-record-label">本次观察</span><p>{row.reason}</p>
                <small>用途：{row.intended_use}<br/>{scopeText(row.scope_json)}<br/>检查时间：{new Date(row.checked_at).toLocaleString('zh-CN')}</small>
                {parse<string[]>(row.evidence_json, []).map(id => {
                  const ev = located.get(id)
                  return ev ? renderEvidence(ev,`检查问题：${c.text}；${names[key]}观察：${row.reason}`,`${row.id}-${id}`)
                    : <p key={id}>证据 {id} 定位记录未读到</p>
                })}
              </div>) : <p>本次没有该维度的检查记录。</p>}{key==='content_authenticity'&&rows.some(row=>!row.specialist_validated)&&<p className="trust-dimension-note">现有来源或媒体观察不构成专业内容真实性验证。</p>}</dd></div>
          })}</dl>
          <p>使用条件：仅适用上列用途和范围；用途、时间、版本、地区或账号变化时重新核对。实际操作仍需用户授权。</p>
        </article>
      }
      return <div className="trust-split"><nav className="trust-question-list" aria-label="核验问题列表">{claims.length ? claims.map(c => <button key={c.id} type="button" className={`trust-question ${c.id === active?.id ? 'active' : ''}`} aria-current={c.id === active?.id ? 'true' : undefined} onClick={() => setActiveClaimId(c.id)}><span className={`trust-claim-tag ${tagClass(c)}`}>{label(c)}</span><span className="trust-question-text">{c.text}</span></button>) : <p className="trust-empty">本次没有需要核实的问题。</p>}{baseline.length > 0 && <p className="trust-baseline-note">已登记 {baseline.length} 条自动核验基线 · 只查关联缺口，不替代独立事实复核</p>}</nav><div className="trust-detail">{active ? detail(active) : <p className="trust-empty">本报告仅有自动核验基线，尚未形成需要核实的问题。</p>}</div></div>
    })()}
    <details className="process-notes trust-materials"><summary>本次可读取的材料（{evidences.length} 条记录，不代表独立来源数）</summary><div className="trust-citation-list">{evidences.map(ev=>renderEvidence(ev,'核验过程中引用的来源材料；具体检查关联请展开上列问题查看。',`source-${ev.id}`))}</div></details>
  </section>
}
