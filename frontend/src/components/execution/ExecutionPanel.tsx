import { useEffect, useRef, useState } from 'react'
import { requestJson } from '../../api/client'

interface Intent { id: string; instruction: string; status: string; last_error: string | null; context_json?: string }
const labels: Record<string, string> = { waiting_user: '等待接入', queued: '排队中', running: '执行中', cancelled: '已取消', failed: '失败', succeeded: '已完成' }
async function request<T>(path: string, body?: unknown): Promise<T> {
  return requestJson<T>(body === undefined ? 'GET' : 'POST', `/agent-executions${path}`, { body })
}

export function ExecutionPanel({ reportId }: { reportId: string }) {
  const [instruction, setInstruction] = useState('')
  const [items, setItems] = useState<Intent[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const pending = useRef<{ instruction: string; key: string } | null>(null)
  useEffect(() => {
    let active = true
    const load = () => request<Intent[]>(`?report_id=${encodeURIComponent(reportId)}`)
      .then(rows => { if (active) setItems(rows) }).catch(e => { if (active) setError(e.message) })
    void load()
    const timer = setInterval(load, 5000)
    return () => { active = false; clearInterval(timer) }
  }, [reportId])
  async function submit() {
    setBusy(true); setError('')
    if (pending.current?.instruction !== instruction) pending.current = { instruction, key: crypto.randomUUID() }
    try {
      await request('', { report_id: reportId, instruction, idempotency_key: pending.current!.key })
      pending.current = null; setInstruction('')
      setItems(await request<Intent[]>(`?report_id=${encodeURIComponent(reportId)}`))
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  async function cancel(id: string) {
    try {
      const item = await request<Intent>(`/${id}/cancel`, {})
      setItems(rows => rows.map(row => row.id === id ? item : row))
    } catch (e) { setError((e as Error).message) }
  }
  return <section className="panel report-section">
    <div className="panel-heading"><h2>交给我的 Agent</h2></div>
    <p>指令关联当前报告。云端执行尚未接通，当前可保存任务和证据版本，网页操作尚不可用。</p>
    <label className="field"><span>希望 Agent 完成什么</span><textarea value={instruction} maxLength={8000} onChange={e => setInstruction(e.target.value)} placeholder="说明负责人、需核实的问题和完成条件" /></label>
    <button className="button button-primary" disabled={busy || !instruction.trim()} onClick={submit}>保存任务</button>
    {error && <p role="alert">{error}</p>}
    {items.map(item => <article key={item.id}>
      <strong>{labels[item.status] || item.status}</strong><p>{item.instruction}</p>
      {item.last_error && <p>{item.last_error}</p>}
      <small>{item.id}</small>
      {['waiting_user', 'queued', 'waiting_investigation'].includes(item.status) && <button className="button" onClick={() => cancel(item.id)}>取消任务</button>}
    </article>)}
  </section>
}
