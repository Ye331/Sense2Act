// Submit and authorize one evidence-limited follow-up through the existing frontend.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { chromium } from 'playwright-core'

const [caseName, investigationId] = process.argv.slice(2)
const forceNew = process.argv.includes('--new')
if (!['apple', 'amazon'].includes(caseName) || !/^inv_[A-Z0-9]+$/.test(investigationId || ''))
  throw new Error('Usage: node create-case-followup-ui.mjs apple|amazon <investigation-id>')
const cases = {
  apple: {
    instruction: '请依据 WWDC25 官方视频和任务相关核验，创建内部评测准备事项：记录当年的设备端与离线介绍，同时核对当前设备、地区和账号可用性；不要对外宣称已经可用。',
    title: 'Apple Foundation Models 当前可用性待核',
    body: '历史材料：Apple WWDC25 官方视频 61–68 秒介绍设备端和离线运行；207 秒说明不为世界知识或高级推理设计；1198–1209 秒要求检查可用性。当前设备、地区和账号结果未知。请按本次报告的任务相关核验记录复核，勿将 2025 年表述外推为当前可用。',
    criteria: '记录实际测试设备、系统版本、地区、账号和 availability 检查结果；未实测前保持未知，不对外承诺。',
  },
  amazon: {
    instruction: '请依据 Amazon 2026 年官方更新和任务相关核验，创建内部竞品范围核查事项：区分 Go/Fresh 自营实体店关闭、Fresh 线上继续与第三方 Just Walk Out；当前部署数量另核。',
    title: 'Amazon 门店调整与 Just Walk Out 范围待核',
    body: 'Amazon 官方 2026-01-27 发布、2026-05-12 更新的文章称关闭 Go/Fresh 自营实体店，同时提及第三方 Just Walk Out 用途。不能从自营门店关闭推出技术整体停止提供；文章中的部署数是历史披露，当前数量未知。',
    criteria: '记录自营实体店、线上 Fresh 和第三方技术的不同范围；取得当前时点的新资料后再更新部署量，不把历史数量写成当前事实。',
  },
}
const data = cases[caseName]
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
  const loaded = page.waitForResponse(response => response.request().method() === 'GET'
    && new URL(response.url()).pathname === '/api/v1/agent-executions')
  await page.getByRole('button', { name: '登录', exact: true }).click()
  const initial = await (await loaded).json()
  if (initial.code !== 0 || !Array.isArray(initial.data)) throw new Error('Execution list did not load')
  if (initial.data.length) await page.locator('.execution-card').filter({ hasText: initial.data[0].id }).waitFor()
  const pending = () => page.locator('article').filter({ hasText: data.instruction })
    .filter({ has: page.getByText('等待授权', { exact: true }) }).first()
  let taskId
  if (forceNew || await pending().count() === 0) {
    await page.getByLabel('希望 Agent 完成什么').fill(data.instruction)
    const saved = page.waitForResponse(response => response.request().method() === 'POST'
      && new URL(response.url()).pathname === '/api/v1/agent-executions')
    await page.getByRole('button', { name: '保存任务' }).click()
    const payload = await (await saved).json()
    if (payload.code !== 0 || !payload.data?.id) throw new Error('New execution was not saved')
    taskId = payload.data.id
  } else {
    const pendingItem = pending()
    await pendingItem.getByText('等待授权', { exact: true }).waitFor()
    const match = (await pendingItem.innerText()).match(/exe_[A-Z0-9]+/)
    if (!match) throw new Error('Saved execution ID not shown')
    taskId = match[0]
  }
  const item = page.locator('article').filter({ hasText: taskId })
  await item.getByRole('button', { name: '指定核查事项并授权' }).click()
  await item.getByLabel('事项标题').fill(data.title)
  await item.getByLabel('事项正文').fill(data.body)
  await item.getByLabel('完成条件').fill(data.criteria)
  await item.getByRole('button', { name: '授权并排队' }).click()
  await item.getByText(/^(排队中|执行中|回读核验中|已完成)$/).waitFor()
  await page.reload()
  await page.locator('article').filter({ hasText: taskId }).getByText(/^(排队中|执行中|回读核验中|已完成)$/).waitFor()
  console.log(`case=${caseName} task_id=${taskId} submitted_and_authorized_in_frontend=true`)
} finally {
  await browser.close()
}
