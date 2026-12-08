// Create one clearly marked P1 task through the existing report page UI.
// This stops at queued; the AgentArts cloud browser worker performs the write.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { chromium } from 'playwright-core'

const settings = Object.fromEntries(readFileSync(resolve('.env'), 'utf8').split(/\r?\n/)
  .map(line => line.match(/^\s*([^#=\s]+)\s*=\s*(.*)$/)).filter(Boolean)
  .map(match => [match[1], match[2].trim().replace(/^(["'])(.*)\1$/, '$2')]))
const password = process.env.SENSE2ACT_TEST_PASSWORD || settings.SEED_ANALYST_PASSWORD
if (!password) throw new Error('Missing local analyst test password')
const origin = process.env.SENSE2ACT_LOCAL_ORIGIN || 'http://127.0.0.1:5190'
const investigationId = 'inv_01M9AYKMB1Y2A7V4R9Q14T0WX8'
const marker = Math.random().toString(36).slice(2, 10)
const instruction = `P1 新南通案例 ${marker}：请根据调查缺口创建一条内部核查事项，先获取采购文件第四章并比对配置和资质；不要宣称我方已满足投标条件。`
const title = `P1 南通 GPU 采购文件第四章核查 ${marker}`
const body = '待核：取得采购文件第四章，逐项核对 GPU 配置、数量、资质要求及更正公告。现有报告未证实我方满足条件，也未核实供货截止时间。'
const criteria = '附上第四章及更正公告来源，列出配置和资质比对结果；未取得文件时如实说明缺口，不作投标承诺。'

const browser = await chromium.launch({ channel: 'msedge', headless: true })
try {
  const page = await browser.newPage()
  page.setDefaultTimeout(30_000)
  await page.goto(`${origin}/#/reports/${investigationId}`)
  await page.getByLabel('邮箱').fill('analyst@sense2act.local')
  await page.getByLabel('密码').fill(password)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await page.getByRole('heading', { name: '交给我的 Agent' }).waitFor()
  await page.getByLabel('希望 Agent 完成什么').fill(instruction)
  await page.getByRole('button', { name: '保存任务' }).click()
  const task = page.locator('article').filter({ hasText: instruction }).first()
  await task.getByText('等待授权').waitFor()
  const taskId = (await task.locator('small').first().innerText()).trim()
  if (!/^exe_[A-Z0-9]+$/.test(taskId)) throw new Error('Task ID was not visible after UI submit')
  await task.getByRole('button', { name: '指定核查事项并授权' }).click()
  await task.getByLabel('事项标题').fill(title)
  await task.getByLabel('事项正文').fill(body)
  await task.getByLabel('完成条件').fill(criteria)
  const assignee = await task.getByLabel('负责人').inputValue()
  if (!assignee) throw new Error('No assignee loaded')
  await task.getByRole('button', { name: '授权并排队' }).click()
  await task.getByText('排队中').waitFor()
  await page.reload()
  await page.locator('article').filter({ hasText: instruction }).getByText('排队中').waitFor()
  console.log(`task_id=${taskId}`)
  console.log(`assignee_id=${assignee}`)
  console.log('frontend_instruction_authorized_after_reload=true')
} finally {
  await browser.close()
}
