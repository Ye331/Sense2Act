import { useEffect, useState } from 'react'
import { requestJson } from '../../api/client'

interface ExecutionEvent { seq: number; phase: string; summary: string; created_at: string }

export function ExecutionHistory({ taskId, status }: { taskId: string; status: string }) {
  const [expanded, setExpanded] = useState(false)
  const [events, setEvents] = useState<ExecutionEvent[]>([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  useEffect(() => {
    if (!expanded) return
    let active = true
    setLoading(true); setError('')
    void requestJson<ExecutionEvent[]>('GET', `/agent-executions/${encodeURIComponent(taskId)}/events`)
      .then(rows => { if (active) setEvents(rows) })
      .catch(reason => { if (active) setError((reason as Error).message) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [taskId, status, expanded])
  return <details className="execution-history" onToggle={event => setExpanded(event.currentTarget.open)}>
    <summary>查看执行记录</summary>
    {loading && <p role="status">正在读取执行记录…</p>}
    {error && <p role="alert">记录读取失败：{error}</p>}
    {!loading && !error && !events.length && <p>暂无执行记录。</p>}
    <ol className="execution-timeline">{events.map((event, index) => <li key={event.seq} className="execution-timeline-item"><span className={`execution-timeline-dot ${index === events.length - 1 ? 'is-current' : ''}`} aria-hidden="true"/><div><time dateTime={event.created_at}>{new Date(event.created_at).toLocaleString('zh-CN')}</time><p>{event.summary}</p></div></li>)}</ol>
  </details>
}
