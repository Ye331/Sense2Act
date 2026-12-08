// Read a completed task and its verified artifact through the existing report UI.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { chromium } from 'playwright-core'

const [taskId, workItemId, investigationId] = process.argv.slice(2)
if (![taskId, workItemId, investigationId].every(Boolean)) {
  throw new Error('Usage: node verify-execution-artifact-ui.mjs <task> <item> <investigation>')
}
const settings = Object.fromEntries(readFileSync(resolve('.env'), 'utf8').split(/\r?\n/)
  .map(line => line.match(/^\s*([^#=\s]+)\s*=\s*(.*)$/)).filter(Boolean)
  .map(match => [match[1], match[2].trim().replace(/^(["'])(.*)\1$/, '$2')]))
const password = process.env.SENSE2ACT_TEST_PASSWORD || settings.SEED_ANALYST_PASSWORD
if (!password) throw new Error('Missing local analyst test password')
const origin = process.env.SENSE2ACT_LOCAL_ORIGIN || 'http://127.0.0.1:5190'

const browser = await chromium.launch({ channel: 'msedge', headless: true })
try {
  const page = await browser.newPage()
  page.setDefaultTimeout(30_000)
  await page.goto(`${origin}/#/reports/${investigationId}`)
  await page.getByLabel('邮箱').fill('analyst@sense2act.local')
  await page.getByLabel('密码').fill(password)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  const task = page.locator('article').filter({ hasText: taskId })
  await task.getByText('已完成', { exact: true }).waitFor()
  const artifact = task.locator(`a[href="#/work-items/${workItemId}"]`)
  await artifact.waitFor()
  await artifact.click()
  await page.getByText(`事项编号：${workItemId}`, { exact: false }).waitFor()
  await page.reload()
  await page.getByText(`事项编号：${workItemId}`, { exact: false }).waitFor()
  console.log('frontend_verified_artifact_link_and_reload=true')
  console.log(`task_id=${taskId}`)
  console.log(`work_item_id=${workItemId}`)
} finally {
  await browser.close()
}
