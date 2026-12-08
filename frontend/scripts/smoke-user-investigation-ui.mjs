// Start a user-requested investigation from a collected document, without a signal.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { chromium } from 'playwright-core'

const settings = Object.fromEntries(readFileSync(resolve('.env'), 'utf8').split(/\r?\n/)
  .map(line => line.match(/^\s*([^#=\s]+)\s*=\s*(.*)$/)).filter(Boolean)
  .map(match => [match[1], match[2].trim().replace(/^(["'])(.*)\1$/, '$2')]))
const password = settings.SEED_ANALYST_PASSWORD
if (!password) throw new Error('Missing local analyst test password')
const marker = Math.random().toString(36).slice(2, 10)
const thenAct = process.argv.includes('--then-act')
const subject = `南通 GPU 公告用户调查 ${marker}`
const question = '核实公告中的预算和采购方式，并说明采购文件第四章未取得时哪些投标条件仍属未知。'
const browser = await chromium.launch({ channel: 'msedge', headless: true })
try {
  const page = await browser.newPage()
  page.setDefaultTimeout(30_000)
  await page.goto('http://127.0.0.1:5190/#/tasks')
  await page.getByLabel('邮箱').fill('analyst@sense2act.local')
  await page.getByLabel('密码').fill(password)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await page.getByRole('button', { name: '发起调查' }).click()
  const dialog = page.getByRole('dialog', { name: '发起调查' })
  await dialog.getByLabel('调查主体').fill(subject)
  await dialog.getByLabel('调查问题').fill(question)
  if (thenAct) await dialog.getByLabel('调查完成后要办的事（可选）').fill('调查完成后创建一条内部核查事项，取得采购文件第四章并核对配置与资质；不得宣称已满足投标条件。')
  await dialog.getByLabel('领域（可选）').fill('GPU 服务器采购')
  const document = dialog.getByLabel('起始原始文档')
  await document.locator('option').filter({ hasText: '江苏省南通市人民检察院GPU服务器建设项目采购公告' }).first().waitFor({ state: 'attached' })
  const option = document.locator('option').filter({ hasText: '江苏省南通市人民检察院GPU服务器建设项目采购公告' }).first()
  const documentId = await option.getAttribute('value')
  await document.selectOption(documentId)
  await dialog.getByRole('button', { name: '发起调查' }).click()
  await page.waitForURL(/#\/tasks\/inv_[A-Z0-9]+/)
  const investigationId = page.url().match(/#\/tasks\/(inv_[A-Z0-9]+)/)?.[1]
  if (!investigationId) throw new Error('Investigation ID missing after user request')
  await page.getByText(subject).first().waitFor()
  if (thenAct) await page.getByText('等待调查完成').first().waitFor()
  console.log(`investigation_id=${investigationId}`)
  console.log(`source_document_id=${documentId}`)
  console.log('user_requested_without_signal_ui=true')
  if (thenAct) console.log('investigate_then_act_waiting_ui=true')
} finally {
  await browser.close()
}
