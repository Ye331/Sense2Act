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
  await page.getByRole('button', { name: /^已完成/ }).click()
  const task = page.locator(`.execution-card[data-task-id="${taskId}"]`)
  await task.getByText('已完成', { exact: true }).waitFor()
  await task.getByText('查看执行记录', { exact: true }).click()
  await task.getByText('已按编号独立回读事项', { exact: false }).waitFor()
  if (process.env.S2A_CAPTURE_PREVIEW === '1') {
    // Capture this component without the unrelated fixed navigation overlay.
    const style = await page.addStyleTag({ content: '.topbar { visibility: hidden !important }' })
    await task.screenshot({ path: '.venv/execution-history-preview.png' })
    await style.evaluate(node => node.remove())
  }
  if (await page.locator('.execution-card-heading > .execution-badge').filter({ hasNotText: '已完成' }).count()) throw new Error('Completed filter includes other task states')
  const artifact = task.locator(`a[href="#/work-items/${workItemId}"]`)
  await artifact.waitFor()
  await artifact.click()
  await page.locator(`[data-work-item-id="${workItemId}"]`).waitFor()
  await page.reload()
  await page.locator(`[data-work-item-id="${workItemId}"]`).waitFor()
  const assignee = await page.locator('p').filter({ hasText: '负责人：' }).first().innerText()
  if (!assignee || assignee.includes('usr_')) throw new Error('Assignee name was not displayed')
  if (process.env.S2A_CAPTURE_PREVIEW === '1') await page.screenshot({ path: '.venv/work-item-preview.png', fullPage: true })
  await page.locator(`a[href="#/tasks/${investigationId}"]`).getByText('查看调查过程').click()
  await page.locator(`[data-investigation-id="${investigationId}"]`).waitFor()
  await page.goto(`${origin}/#/work-items/${workItemId}`)
  await page.locator(`a[href="#/reports/${investigationId}"]`).getByText('查看完整报告与任务核验').click()
  await page.getByRole('heading', { name: '调查报告' }).waitFor()
  await page.getByRole('region', { name: '任务相关可信核验' }).waitFor()
  console.log('frontend_verified_artifact_name_related_links_and_reload=true')
  console.log(`task_id=${taskId}`)
  console.log(`work_item_id=${workItemId}`)
} finally {
  await browser.close()
}
