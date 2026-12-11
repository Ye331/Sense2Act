import { useEffect, useRef, useState } from 'react'
import { requestJson } from '../../api/client'
export type Message = { id: number; role:'user'|'agent'; content: string; plan_revision?:number; document_version?:number; created_at: string }
type Conversation = { active_status:string; active_plan_state?:string; document_id?:string }
export function TaskMessages({ taskId, status, onSaved, onMessagesChange, onViewContent, userName, planningAvailable = true }: { taskId: string; status: string; onSaved: () => void; onMessagesChange: (messages: Message[]) => void; onViewContent: () => void; userName: string; planningAvailable?: boolean }) {
  const [messages, setMessages] = useState<Message[]>([])
  const [conversation,setConversation]=useState<Conversation|null>(null)
  const [text, setText] = useState(''), [error, setError] = useState(''), [busy, setBusy] = useState(false)
  const pending = useRef<{ text: string; key: string } | null>(null)
  const path = `/agent-executions/${taskId}/conversation`
  useEffect(() => { let active = true; const load=async()=>{try{const [rows,state]=await Promise.all([requestJson<Message[]>('GET', `${path}/messages`),requestJson<Conversation>('GET',path)]);if(active){setMessages(rows);onMessagesChange(rows);setConversation(state);setError('')}}catch(e){if(active)setError((e as Error).message)}};void load();const timer=setInterval(load,5000);return () => { active = false;clearInterval(timer) } }, [path])
  async function submit() {
    setBusy(true); setError('')
    if (pending.current?.text !== text) pending.current = { text, key: crypto.randomUUID() }
    try {
      const state=await requestJson<Conversation>('POST', `${path}/messages`, { body: { content: text, request_key: pending.current!.key } })
      pending.current = null; setText(''); onSaved()
      setConversation(state);const rows=await requestJson<Message[]>('GET', `${path}/messages`);setMessages(rows);onMessagesChange(rows)
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  const canSend=planningAvailable&&!!conversation&&(status==='waiting_user'||(status==='succeeded'&&!!conversation.document_id))&&
    (['succeeded','failed','cancelled'].includes(conversation.active_status)||
      (conversation.active_status==='waiting_user'&&!['queued','running','waiting_investigation'].includes(conversation.active_plan_state||'')))
  const planning=conversation?.active_status==='waiting_user'&&['queued','running','waiting_investigation'].includes(conversation.active_plan_state||'')
  const saving=['queued','running','verifying'].includes(conversation?.active_status||status)
  return <section className="task-messages" aria-label="任务对话"><div className="task-messages-heading"><div><small>同一任务 · 按时间记录</small><h3>任务对话</h3></div><button type="button" className="button button-secondary" onClick={onViewContent}>查看任务内容 →</button></div><div className="task-message-list">{messages.map(message => <article key={message.id} className={`conversation-message role-${message.role}`}><small><strong>{message.role==='user'?`我（${userName}）`:'Agent'}</strong>{message.plan_revision?` · 草稿第 ${message.plan_revision} 轮`:''}{message.document_version?` · 基于文档第 ${message.document_version} 版`:''} · {new Date(message.created_at).toLocaleString('zh-CN')}</small><p>{message.content}</p></article>)}</div>{planning&&<p className="task-composer-status" role="status">本轮正在规划。草稿出现后可继续提出修改，新要求会进入下一轮规划。</p>}{!planning&&saving&&<p className="task-composer-status" role="status">当前版本正在保存和回读；完成后可继续提出修改。</p>}{(canSend||planning||saving)&&<div className={`task-chat-composer${canSend?'':' is-blocked'}`}><div className="task-chat-composer-title"><span aria-hidden="true">✦</span><div><strong>{status==='succeeded'?'继续修改这份文档':'告诉 Agent 下一步怎么改'}</strong><small>{canSend?'写下具体要求，发送后会生成新草稿供你确认':'可以先整理想法，当前阶段完成后再发送'}</small></div></div><label className="field"><span className="sr-only">补充本次目标或修改草稿</span><textarea value={text} onChange={e => setText(e.target.value)} maxLength={4000} disabled={!planningAvailable} placeholder={status==='succeeded'?'例如：把结论写短，补充账号地区核查步骤':'例如：用英语写，并把地区条件放在前面'}/></label><div className="task-chat-composer-footer"><small>{canSend?'发送后 Agent 会重新读取依据；确认新版后才保存。':planningAvailable?'暂不能发送，文字会保留在本页。':'当前无法继续对话。'}</small><button type="button" className="button button-primary" disabled={busy||!canSend||!text.trim()} onClick={submit}>发送给 Agent →</button></div></div>}{error && <p role="alert">{error}</p>}</section>
}
