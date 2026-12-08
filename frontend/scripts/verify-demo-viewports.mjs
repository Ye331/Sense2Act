// Check that the report task/trust area remains usable at two recording sizes.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { chromium } from 'playwright-core'

const investigation = process.argv[2] || 'inv_01M9B6A6X8WT0E11MZ8VJNZYMN'
if (!/^inv_[A-Z0-9]+$/.test(investigation)) throw new Error('Invalid investigation ID')
const settings = Object.fromEntries(readFileSync(resolve('.env'), 'utf8').split(/\r?\n/)
  .map(line => line.match(/^\s*([^#=\s]+)\s*=\s*(.*)$/)).filter(Boolean)
  .map(match => [match[1], match[2].trim().replace(/^(["'])(.*)\1$/, '$2')]))
const browser = await chromium.launch({ channel: 'msedge', headless: true })
try {
  for (const [width, height] of [[1366, 768], [1920, 1080]]) {
    const page = await browser.newPage({ viewport: { width, height } })
    page.setDefaultTimeout(30_000)
    await page.goto(`http://127.0.0.1:5190/#/reports/${investigation}`)
    await page.getByLabel('邮箱').fill('analyst@sense2act.local')
    await page.getByLabel('密码').fill(settings.SEED_ANALYST_PASSWORD)
    await page.getByRole('button', { name: '登录', exact: true }).click()
    await page.getByRole('heading', { name: '交给我的 Agent' }).waitFor()
    await page.locator('section[aria-label="任务相关可信核验"] details summary').first().click()
    const trust = page.locator('section[aria-label="任务相关可信核验"] dt').filter({ hasText: '内容真实性' }).first()
    await trust.scrollIntoViewIfNeeded()
    if (!await trust.isVisible()) throw new Error(`${width}: trust dimension hidden`)
    const task = page.getByLabel('希望 Agent 完成什么')
    await task.scrollIntoViewIfNeeded()
    if (!await task.isVisible()) throw new Error(`${width}: task input hidden`)
    const overflow = await page.evaluate(() => ({
      document: document.documentElement.scrollWidth - innerWidth,
      body: document.body.scrollWidth - innerWidth,
    }))
    if (overflow.document > 2 || overflow.body > 2) throw new Error(`${width}: horizontal overflow ${JSON.stringify(overflow)}`)
    const trustWidth = await page.locator('.trust-panel').evaluate(node => node.getBoundingClientRect().width)
    if (trustWidth < 650) throw new Error(`${width}: trust content squeezed into a narrow column`)
    if (process.env.S2A_CAPTURE_PREVIEW === '1') {
      await page.locator('section[aria-label="任务相关可信核验"]').screenshot({ path: `.venv/trust-preview-${width}.png` })
      await page.locator('.execution-panel').screenshot({ path: `.venv/execution-preview-${width}.png` })
    }
    console.log(`viewport=${width}x${height} trust_visible=true task_visible=true horizontal_overflow=false`)
    await page.close()
  }
} finally {
  await browser.close()
}
