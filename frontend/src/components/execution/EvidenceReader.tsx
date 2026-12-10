import { useEffect, useId, useRef } from 'react'

export interface EvidenceReading {
  title: string
  excerpt: string
  context: string
  limit: string
  location: string
  href?: string
  linkLabel?: string
  metadata?: { label: string; value: string }[]
  locator?: unknown
}

export function safeSourceUrl(value?: string): string | undefined {
  try { const url = new URL(value || ''); return ['http:', 'https:'].includes(url.protocol) ? url.href : undefined } catch { return undefined }
}
export function sourceHost(value?: string): string {
  try { return new URL(safeSourceUrl(value) || '').hostname } catch { return '已保存来源快照' }
}
export function evidenceLocation(locator: unknown): string {
  if (!locator || typeof locator !== 'object') return '未登记具体位置'
  const value = locator as Record<string, unknown>
  if (typeof value.start_ms === 'number') return `视频 ${value.start_ms / 1000}–${Number(value.end_ms ?? value.start_ms) / 1000} 秒`
  if (typeof value.page === 'number') return `第 ${value.page} 页`
  if (typeof value.selector === 'string' && value.selector) return value.selector
  return '完整定位信息见原始记录'
}

/** Modal drawer on desktop; an in-flow reader on narrow screens. */
export function EvidenceReader({ evidence, onClose }: { evidence: EvidenceReading; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const closeButton = useRef<HTMLButtonElement>(null)
  const titleId = useId()
  useEffect(() => {
    const element = dialog.current!
    const trigger = document.activeElement as HTMLElement | null
    const media = window.matchMedia('(min-width: 1001px)')
    const show = () => {
      element.close()
      if (media.matches) element.showModal(); else element.show()
      closeButton.current?.focus({ preventScroll: true })
      if (!media.matches) element.scrollIntoView({ block: 'start' })
    }
    show(); media.addEventListener('change', show)
    return () => {
      const restore = element.contains(document.activeElement) || document.activeElement === document.body
      media.removeEventListener('change', show); element.close()
      if (restore && trigger?.isConnected) trigger.focus({ preventScroll: true })
    }
  }, [])
  return <dialog ref={dialog} className="trust-evidence-reader" aria-labelledby={titleId}
    onCancel={event => { event.preventDefault(); onClose() }}
    onKeyDown={event => { if (event.key === 'Escape') { event.preventDefault(); onClose() } }}>
    <header><div><span className="trust-record-label">引用阅读</span><h3 id={titleId}>{evidence.title}</h3></div><button ref={closeButton} className="button button-secondary" onClick={onClose} aria-label="关闭依据阅读">关闭 ×</button></header>
    <div className="evidence-reader-context"><h4>用于核对什么</h4><p>{evidence.context}</p></div>
    <dl className="evidence-reader-meta"><div><dt>引用位置</dt><dd>{evidence.location}</dd></div>{evidence.metadata?.map(item => <div key={item.label}><dt>{item.label}</dt><dd>{item.value}</dd></div>)}</dl>
    <h4>保存的原文与观察</h4><blockquote>{evidence.excerpt || '该记录未保存文字摘录，请查看已有定位或关联观察。'}</blockquote>
    <div className="evidence-reader-limit"><h4>本条引用的使用范围</h4><p>{evidence.limit}</p></div>
    {evidence.href && <a className="button button-primary" href={evidence.href} target={evidence.href.startsWith('http') ? '_blank' : undefined} rel="noreferrer">{evidence.linkLabel || '打开原始来源 ↗'}</a>}
    {evidence.locator != null && <details><summary>查看原始定位记录</summary><pre>{JSON.stringify(evidence.locator, null, 2)}</pre></details>}
  </dialog>
}
