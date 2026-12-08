// Inspect the live WWDC25 five-dimension cards, source locator, and explicit unknown.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { chromium } from 'playwright-core'

const [investigationId, reportId] = process.argv.slice(2)
if (!/^inv_[A-Z0-9]+$/.test(investigationId || '') || !/^rep_[A-Z0-9]+$/.test(reportId || ''))
  throw new Error('Usage: node verify-trust-ui.mjs <investigation-id> <report-id>')
const settings = Object.fromEntries(readFileSync(resolve('.env'), 'utf8').split(/\r?\n/)
  .map(line => line.match(/^\s*([^#=\s]+)\s*=\s*(.*)$/)).filter(Boolean)
  .map(match => [match[1], match[2].trim().replace(/^(["'])(.*)\1$/, '$2')]))
const browser = await chromium.launch({ channel: 'msedge', headless: true })
try {
  const page = await browser.newPage()
  page.setDefaultTimeout(30_000)
  await page.goto(`http://127.0.0.1:5190/#/reports/${investigationId}`)
  await page.getByLabel('邮箱').fill('analyst@sense2act.local')
  await page.getByLabel('密码').fill(settings.SEED_ANALYST_PASSWORD)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  const panel = page.getByRole('region', { name: '任务相关可信核验' })
  await panel.getByText('任务追加待核声明 3 条', { exact: false }).waitFor()
  const historical = panel.locator('details').filter({ hasText: '设备端模型并可离线运行' })
  await historical.locator('summary').click()
  await historical.getByRole('link', { name: '视频 61–66 秒 · 打开原始来源' }).first().waitFor()
  await historical.getByText('内容真实性：未检查', { exact: false }).waitFor()
  await historical.getByText('本次用途判定：适用于所列用途', { exact: false }).waitFor()
  const wrong = panel.locator('details').filter({ hasText: '适合世界知识和高级推理' })
  await wrong.locator('summary').click()
  await wrong.getByText('事实真实性：反驳', { exact: false }).waitFor()
  await wrong.getByText('本次用途判定：条件不成立，拒绝采信', { exact: false }).waitFor()
  const unknown = panel.locator('details').filter({ hasText: '当前该用户的设备和账号' })
  await unknown.locator('summary').click()
  await unknown.getByText('语境一致性：未定', { exact: false }).waitFor()
  await unknown.getByText('事实真实性：未检查', { exact: false }).waitFor()
  await unknown.getByText('本次用途判定：未知，需继续核对', { exact: false }).waitFor()
  await page.reload()
  await panel.getByText('任务追加待核声明 3 条', { exact: false }).waitFor()
  console.log(`trust_ui_success_refuted_unknown_and_reload=true report_id=${reportId}`)
} finally {
  await browser.close()
}
