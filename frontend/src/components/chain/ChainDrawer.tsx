// 详情抽屉:点节点/边打开,不跳页、不查主库——只读 chain_web.v1 的 details 延迟区。
// internal 材料 detail_ref 为空(无内容可看),本抽屉根本不会被打开;字段空缺一律如实显示"未记录"。
import type { ChainWebPayload, ChainWebVerificationItem } from '../../types/chainWeb'

const TYPE_LABEL: Record<string, string> = { evidence: '来源证据', claim: '事实命题', verification: '交叉验证', hypothesis: '结论假设', ruling: '逐条裁定', group: '命题组' }

function Empty() { return <span className="chain-empty">未记录</span> }

function KV({ k, children }: { k: string; children: React.ReactNode }) {
  return <div className="drawer-kv"><dt>{k}</dt><dd>{children}</dd></div>
}

function LegacyNote({ legacy, masked }: { legacy?: boolean; masked?: boolean }) {
  if (masked) return <p className="drawer-note">该件已脱敏(masked),原文不上前端。</p>
  if (legacy) return <p className="drawer-note">引文形态 = legacy 回落:该录制件早于 S6 归档 quote/reason 落地,属配对纪律的自然结果,以定位符(root/src/num)为准。</p>
  return null
}

export function ChainDrawer({ payload, detailRef, onClose }: { payload: ChainWebPayload; detailRef: string; onClose: () => void }) {
  const detail = payload.details[detailRef]
  const kind = detailRef.split(':')[0]
  return <aside className="chain-drawer" aria-label="详情抽屉">
    <div className="chain-drawer-head">
      <span className="chain-drawer-kind">{TYPE_LABEL[kind] ?? kind}</span>
      <code className="drawer-ref">{detailRef}</code>
      <button className="drawer-close" onClick={onClose} aria-label="关闭详情">✕</button>
    </div>
    <div className="chain-drawer-body">
      {!detail ? <p className="drawer-note">该节点无详情内容(internal 材料仅显示定位符,全文不上前端)。</p> :
        kind === 'evidence' ? <EvidenceDetail p={payload} ref_={detailRef} d={detail as { title: string; excerpt: string; platform: string | null; published_at: string | null; source_url: string; collected_at: string }} /> :
        kind === 'claim' ? <ClaimDetail p={payload} ref_={detailRef} d={detail as { gist: string; text: string; category: string; entities: string[]; transitions: ChainWebPayload['timeline'] }} /> :
        kind === 'verification' ? <VerificationDetail p={payload} ref_={detailRef} d={detail as { items: ChainWebVerificationItem[]; threshold_note: string }} /> :
        kind === 'hypothesis' ? <HypothesisDetail p={payload} d={detail as ChainWebPayload['conclusions'][number]} /> :
        kind === 'ruling' ? <RulingDetail d={detail as { ruling: string; quote: string | null; reason: string | null; legacy?: boolean; masked?: boolean; root: string; src: string; num: string; title: string }} /> :
        <GroupDetail d={detail as { name: string; members: string[]; polarity: { n_pos: number; n_rev: number; n_none: number } }} />}
    </div>
  </aside>
}

function EvidenceDetail({ p, ref_, d }: { p: ChainWebPayload; ref_: string; d: { title: string; excerpt: string; platform: string | null; published_at: string | null; source_url: string; collected_at: string } }) {
  const ev = p.evidence.find(e => ref_.endsWith(`:${e.evidence_id}`))
  const hasContent = !!(d.title || d.excerpt)
  return <>
    {hasContent ? <h3>{d.title || '(无标题)'}</h3> : <p className="drawer-note">该件为 internal 敏感材料:仅定位符,内容不上前端。</p>}
    {d.excerpt && <blockquote className="drawer-quote">{d.excerpt}</blockquote>}
    <dl>
      <KV k="平台">{d.platform ?? <Empty />}</KV>
      <KV k="发布时间">{d.published_at ?? <Empty />}</KV>
      <KV k="采集时间">{d.collected_at || <Empty />}</KV>
      {ev && <>
        <KV k="谱系根">{ev.lineage_root || '—'}{ev.same_root_count > 1 && <span className="chip chip-same"> 同源 {ev.same_root_count} 件(折一根)</span>}</KV>
        <KV k="强度">{[ev.authoritative && '权威登记源', ev.party && '当事方自证'].filter(Boolean).join(' · ') || '普通来源'}</KV>
        <KV k="敏感性">{ev.sensitivity}</KV>
      </>}
    </dl>
    {d.source_url && <p className="drawer-url">
      <a href={d.source_url} target="_blank" rel="noreferrer noopener">查看出处链接 ↗</a>
      <small>出处仅为已记录定位;第三方页面可能随时间变化,以本页记录的标题/摘录为准。</small>
    </p>}
  </>
}

function ClaimDetail({ p, ref_, d }: { p: ChainWebPayload; ref_: string; d: { gist: string; text: string; category: string; entities: string[]; transitions: ChainWebPayload['timeline'] } }) {
  const claim = p.claims.find(c => ref_.endsWith(`:${c.claim_id}`))
  return <>
    <h3>{d.gist}</h3>
    <dl>
      <KV k="状态">{claim?.status || '—'}</KV>
      <KV k="类别">{d.category || '—'}</KV>
      <KV k="状态史">{claim?.history || '—'}</KV>
      <KV k="证据锚点">{claim?.anchor_name || '—'}</KV>
      {claim?.gap && <KV k="缺口">{claim.gap}</KV>}
      {claim?.flipback_note && <KV k="翻转史">{claim.flipback_note}</KV>}
      {d.entities.length > 0 && <KV k="涉及实体">{d.entities.join('、')}</KV>}
    </dl>
    {d.text && <><h4>原文记载</h4><blockquote className="drawer-quote">{d.text}</blockquote></>}
    {claim?.ruling_summary && <dl>
      <KV k="裁定账">支持 {claim.ruling_summary.support} / 矛盾 {claim.ruling_summary.contra} / 时效 {claim.ruling_summary.temporal} / 独立根 {claim.ruling_summary.n_roots}(材料 {claim.ruling_summary.n_items} 件,同根折叠 {claim.ruling_summary.n_dup_root})</KV>
    </dl>}
    {d.transitions.length > 0 && <>
      <h4>状态演变(只读 transitions)</h4>
      <ul className="drawer-transitions">{d.transitions.map((t, i) => <li key={i}><span className="mono">R{t.round}</span> {t.old_status} → <b>{t.new_status}</b>{t.evidence_id && <code className="drawer-ref"> {t.evidence_id}</code>}{t.cause && <span> · {t.cause}</span>}</li>)}</ul>
    </>}
  </>
}

function VerificationDetail({ p, ref_, d }: { p: ChainWebPayload; ref_: string; d: { items: ChainWebVerificationItem[]; threshold_note: string } }) {
  const v = p.verification.find(x => ref_.endsWith(`:${x.claim_id}`))
  const items = d.items ?? []
  return <>
    <h3>交叉验证</h3>
    {v && <dl>
      <KV k="当前状态">{v.status}</KV>
      <KV k="独立根 / 材料"><b>{v.n_independent_roots}</b> 根 / {v.n_items} 件(同根折叠 {v.n_dup_root})</KV>
      <KV k="计数">支持 {v.n_support} · 矛盾 {v.n_contra} · 时效刷新 {v.n_temporal}</KV>
      {v.unruled_nums.length > 0 && <KV k="未裁编号">{v.unruled_nums.join('、')}</KV>}
    </dl>}
    {v?.threshold_note ? <p className="drawer-note">门槛说明:{v.threshold_note}</p> : null}
    <h4>逐件裁定</h4>
    <ul className="drawer-rulings">
      {items.map((it, i) => <li key={i}>
        <span className={`chip chip-ruling-${it.ruling === '支持' ? 'pos' : it.ruling === '矛盾' ? 'neg' : 'other'}`}>{it.ruling}</span>
        <b>{it.num}</b> {it.title}
        <span className="drawer-src">{it.root !== it.src ? `${it.src} · 根:${it.root}` : it.src}{it.dup_root && ' · 同根折算'}</span>
        <LegacyNote legacy={it.legacy} masked={it.masked} />
        {it.quote && <blockquote className="drawer-quote">{it.quote}</blockquote>}
        {it.reason && <p className="drawer-reason">裁定理由:{it.reason}</p>}
      </li>)}
    </ul>
  </>
}

function HypothesisDetail({ p, d }: { p: ChainWebPayload; d: ChainWebPayload['conclusions'][number] }) {
  return <>
    <h3>{d.label}{d.chosen ? '(主结论)' : '(次选假设)'}</h3>
    <p className="chain-verdict">{d.verdict_line}</p>
    <dl>
      <KV k="票型">支持 {d.ticket.support} · 拆台 {d.ticket.counter} · 在查 {d.ticket.checking}</KV>
      <KV k="成员命题">{d.n_members} 条,已证实 {d.n_verified} 条</KV>
      {d.runners_up.length > 0 && <KV k="竞争假设">{d.runners_up.join('、')}</KV>}
    </dl>
    <h4>分组票型</h4>
    <ul className="drawer-groups">{d.group_polarity.map((g, i) => <li key={i}><b>{g.group}</b> · 支持 {g.n_pos} / 拆台 {g.n_rev} / 中性 {g.n_none}</li>)}</ul>
    <h4>成员命题</h4>
    <ul className="drawer-members">{d.member_ids.map(id => {
      const c = p.claims.find(x => x.claim_id === id)
      return <li key={id}><span className={`chain-status chain-status-${c?.status === '已证实' ? 'verified' : c?.status === '矛盾' ? 'contra' : 'pending'}`}>{c?.status ?? '—'}</span> {c?.gist ?? id}</li>
    })}</ul>
  </>
}

function RulingDetail({ d }: { d: { ruling: string; quote: string | null; reason: string | null; legacy?: boolean; masked?: boolean; root: string; src: string; num: string; title: string } }) {
  return <>
    <h3>裁定:{d.ruling}</h3>
    <dl>
      <KV k="证据">{d.num} {d.title}</KV>
      <KV k="定位">{d.src}{d.root !== d.src && ` · 根:${d.root}`}</KV>
    </dl>
    <LegacyNote legacy={d.legacy} masked={d.masked} />
    {d.quote && <><h4>引用片段</h4><blockquote className="drawer-quote">{d.quote}</blockquote></>}
    {d.reason && <p className="drawer-reason">裁定理由:{d.reason}</p>}
    {!d.quote && !d.reason && !d.legacy && !d.masked && <p className="drawer-note">本条裁定未携带引文/理由字段。</p>}
  </>
}

function GroupDetail({ d }: { d: { name: string; members: string[]; polarity: { n_pos: number; n_rev: number; n_none: number } } }) {
  return <>
    <h3>{d.name}</h3>
    <dl><KV k="票型">支持 {d.polarity.n_pos} · 拆台 {d.polarity.n_rev} · 中性 {d.polarity.n_none}</KV></dl>
    <h4>成员</h4>
    <ul className="drawer-members">{d.members.map(m => <li key={m}><code className="drawer-ref">{m}</code></li>)}</ul>
  </>
}
