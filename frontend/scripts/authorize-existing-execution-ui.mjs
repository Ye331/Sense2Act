// Authorize one previously requested internal follow-up item after its report exists.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { chromium } from 'playwright-core'

const [investigationId, taskId] = process.argv.slice(2)
if (!investigationId || !taskId) throw new Error('Usage: node authorize-existing-execution-ui.mjs <inv> <exe>')
const settings = Object.fromEntries(readFileSync(resolve('.env'), 'utf8').split(/\r?\n/)
  .map(line => line.match(/^\s*([^#=\s]+)\s*=\s*(.*)$/)).filter(Boolean)
  .map(match => [match[1], match[2].trim().replace(/^(["'])(.*)\1$/, '$2')]))
const title = 'P2 南通 GPU 采购文件第四章待核事项'
const body = '待核：获取采购文件第四章与更正公告，核对 GPU 配置、数量、资质条件。现有报告不能证明我方满足投标条件。'
const criteria = '附官方文件定位和比对记录；文件未取得时明确缺口，不作投标承诺。'
const browser = await chromium.launch({ channel: 'msedge', headless: true })
try {
  const page = await browser.newPage()
  page.setDefaultTimeout(30_000)
  await page.goto(`http://127.0.0.1:5190/#/reports/${investigationId}`)
  await page.getByLabel('邮箱').fill('analyst@sense2act.local')
  await page.getByLabel('密码').fill(settings.SEED_ANALYST_PASSWORD)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  const task = page.locator('article').filter({ hasText: taskId }).first()
  await task.getByText('等待授权').waitFor()
  await task.getByRole('button', { name: '指定核查事项并授权' }).click()
  await task.getByLabel('事项标题').fill(title)
  await task.getByLabel('事项正文').fill(body)
  await task.getByLabel('完成条件').fill(criteria)
  await task.getByRole('button', { name: '授权并排队' }).click()
  await task.getByText('排队中').waitFor()
  await page.reload()
  await page.locator('article').filter({ hasText: taskId }).getByText('排队中').waitFor()
  console.log('existing_execution_authorized_after_reload=true')
  console.log(`task_id=${taskId}`)
} finally {
  await browser.close()
}
