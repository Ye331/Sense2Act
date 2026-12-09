// Read-only inspection of an actual model-generated plan at recording sizes.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { chromium } from 'playwright-core'

const task=process.argv[2],investigation=process.argv[3]
if(!/^exe_[A-Z0-9]+$/.test(task||'')||!/^inv_[A-Z0-9]+$/.test(investigation||''))throw new Error('Task and investigation IDs required')
const settings=Object.fromEntries(readFileSync(resolve('.env'),'utf8').split(/\r?\n/).map(line=>line.match(/^\s*([^#=\s]+)\s*=\s*(.*)$/)).filter(Boolean).map(m=>[m[1],m[2].trim().replace(/^(["'])(.*)\1$/,'$2')]))
const browser=await chromium.launch({channel:'msedge',headless:true})
try {
  for(const [width,height] of [[1366,768],[1920,1080]]) {
    const page=await browser.newPage({viewport:{width,height}})
    page.setDefaultTimeout(30000)
    await page.goto(`http://127.0.0.1:5190/#/reports/${investigation}`)
    await page.getByLabel('邮箱').fill('analyst@sense2act.local')
    await page.getByLabel('密码').fill(settings.SEED_ANALYST_PASSWORD)
    await page.getByRole('button',{name:'登录',exact:true}).click()
    const card=page.locator(`.execution-card[data-task-id="${task}"]`)
    await card.getByRole('heading',{name:'草稿待确认',exact:true}).waitFor()
    const panel=card.getByRole('region',{name:'Agent 计划与草稿'})
    await panel.scrollIntoViewIfNeeded()
    const screenshotStyle=await page.addStyleTag({content:'.topbar { visibility:hidden!important }'})
    await panel.screenshot({path:`.venv/agent-plan-${width}.png`})
    await screenshotStyle.evaluate(node=>node.remove())
    console.log(JSON.stringify({viewport:width,textareas:await panel.locator('textarea').count()}))
    const field=panel.getByLabel('正文',{exact:true})
    if(!(await field.inputValue()).trim())throw new Error('Empty actual draft')
    if(await card.getByRole('button',{name:'手工指定核查事项并授权'}).count())throw new Error('Legacy grant exposed on planned task')
    const confirm=panel.getByRole('button',{name:/确认第 .* 版并执行/})
    if(await panel.getByRole('checkbox').count()) {
      if(!await confirm.isDisabled())throw new Error('Alternative action requires explicit acceptance')
    }
    const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)
    if(overflow>2)throw new Error('Horizontal overflow')
    console.log(JSON.stringify({viewport:`${width}x${height}`,draft_visible:true,legacy_grant_hidden:true,horizontal_overflow:false}))
    await page.close()
  }
} finally {await browser.close()}
