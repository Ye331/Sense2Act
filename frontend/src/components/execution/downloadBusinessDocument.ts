import { session } from '../../api/client'

export async function downloadBusinessDocument(id: string, title: string, version?:number): Promise<void> {
  const response = await fetch(`/api/v1/business-documents/${encodeURIComponent(id)}/export${version?`?version=${version}`:''}`, {
    headers: { Authorization: `Bearer ${session.token()}` },
  })
  if (!response.ok) throw new Error('下载失败，请重试')
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  const safeTitle = title.trim().replace(/[\\/:*?"<>|\x00-\x1f]/g, '_').slice(0, 48) || '说明文档'
  link.href = url
  link.download = `${safeTitle}-${id}${version?`-v${version}`:''}.md`
  document.body.append(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
