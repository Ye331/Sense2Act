// Run from repository root after `docker compose up -d --build postgres api frontend`.
// Uses a local test account; never prints the password or JWT.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { chromium } from 'playwright-core'

const settings = Object.fromEntries(readFileSync(resolve('.env'), 'utf8').split(/\r?\n/)
  .map(line => line.match(/^\s*([^#=\s]+)\s*=\s*(.*)$/))
  .filter(Boolean)
  .map(match => [match[1], match[2].trim().replace(/^(["'])(.*)\1$/, '$2')]))
const password = process.env.SENSE2ACT_TEST_PASSWORD || settings.SEED_ANALYST_PASSWORD
if (!password) throw new Error('Set SENSE2ACT_TEST_PASSWORD or SEED_ANALYST_PASSWORD in local .env')
const origin = process.env.SENSE2ACT_LOCAL_ORIGIN || 'http://127.0.0.1:5190'
const email = process.env.SENSE2ACT_TEST_EMAIL || 'analyst@sense2act.local'
const marker = Math.random().toString(36).slice(2, 12)
const title = `P0 浏览器表单回读测试 ${marker}`
const body = '非敏感测试事项：核对业务页面保存后仍可读取。'
const criteria = '刷新详情页后，标题、正文、负责人和完成条件保持一致。'

const browser = await chromium.launch({ channel: 'msedge', headless: true })
try {
  const page = await browser.newPage()
  page.setDefaultTimeout(30_000)
  await page.goto(`${origin}/#/work-items`)
  await page.getByLabel('邮箱').fill(email)
  await page.getByLabel('密码').fill(password)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await page.getByRole('heading', { name: '业务事项' }).waitFor()
  await page.getByLabel('标题').fill(title)
  await page.getByLabel('正文').fill(body)
  await page.getByLabel('完成条件').fill(criteria)
  const selectedAssignee = await page.getByLabel('负责人', { exact: true }).inputValue()
  if (!selectedAssignee) throw new Error('No assignee selected')
  await page.getByRole('button', { name: '保存事项' }).click()
  await page.waitForURL(/#\/work-items\/wki_[A-Z0-9]+$/)
  const id = page.url().split('/').at(-1)
  await page.reload()
  await page.getByRole('heading', { name: title }).waitFor()
  const detail = await page.locator('.main-content').innerText()
  if (![title, body, criteria, selectedAssignee, id, '待接手'].every(value => detail.includes(value)))
    throw new Error('Saved item detail did not match the browser form after reload')
  console.log(`work_item_id=${id}`)
  console.log('browser_form_save_reload_readback=true')
} finally {
  await browser.close()
}
