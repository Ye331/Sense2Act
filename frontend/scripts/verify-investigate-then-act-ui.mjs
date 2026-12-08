// Verify a user-requested investigation resumed its linked execution after report publication.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { chromium } from 'playwright-core'

const investigationId = process.argv[2]
if (!/^inv_[A-Z0-9]+$/.test(investigationId || '')) throw new Error('Investigation ID required')
const settings = Object.fromEntries(readFileSync(resolve('.env'), 'utf8').split(/\r?\n/)
  .map(line => line.match(/^\s*([^#=\s]+)\s*=\s*(.*)$/)).filter(Boolean)
  .map(match => [match[1], match[2].trim().replace(/^(["'])(.*)\1$/, '$2')]))
const browser = await chromium.launch({ channel: 'msedge', headless: true })
try {
  const page = await browser.newPage()
  page.setDefaultTimeout(30_000)
  await page.goto(`http://127.0.0.1:5190/#/tasks/${investigationId}`)
  await page.getByLabel('邮箱').fill('analyst@sense2act.local')
  await page.getByLabel('密码').fill(settings.SEED_ANALYST_PASSWORD)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await page.getByText('用户主动调查 · 无预存信号').waitFor()
  await page.getByText('等待你授权事项').waitFor()
  await page.getByRole('link', { name: '查看报告与授权入口' }).waitFor()
  await page.reload()
  await page.getByText('等待你授权事项').waitFor()
  console.log('investigation_then_act_resumed_after_reload=true')
  console.log(`investigation_id=${investigationId}`)
} finally {
  await browser.close()
}
