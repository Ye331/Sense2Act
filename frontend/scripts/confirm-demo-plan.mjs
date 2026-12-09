// Explicit recording acceptance: confirm only a task created in this run's local manifest.
import { readFileSync,appendFileSync } from 'node:fs'
import { chromium } from 'playwright-core'
const task=process.argv[2]
const runs=readFileSync('.venv/g4-planning-runs.jsonl','utf8').trim().split('\n').map(JSON.parse)
const run=runs.find(r=>r.execution_id===task)
if(!run)throw new Error('Task is not in the current demo manifest')
const settings=Object.fromEntries(readFileSync('.env','utf8').split(/\r?\n/).map(s=>s.match(/^\s*([^#=\s]+)\s*=\s*(.*)$/)).filter(Boolean).map(m=>[m[1],m[2].trim().replace(/^(["'])(.*)\1$/,'$2')]))
const browser=await chromium.launch({channel:'msedge',headless:true})
try {
  const page=await browser.newPage({viewport:{width:1366,height:768}})
  await page.goto(`http://127.0.0.1:5190/#/reports/${run.investigation_id}`)
  await page.getByLabel('邮箱').fill('analyst@sense2act.local')
  await page.getByLabel('密码').fill(settings.SEED_ANALYST_PASSWORD)
  await page.getByRole('button',{name:'登录',exact:true}).click()
  const card=page.locator(`.execution-card[data-task-id="${task}"]`)
  const panel=card.getByRole('region',{name:'Agent 计划与草稿'})
  if(process.argv.includes('--recheck')) {
    await panel.getByRole('button',{name:'重新检查本版草稿',exact:true}).click()
  }
  await panel.getByRole('heading',{name:'草稿待确认',exact:true}).waitFor()
  if(await panel.getByRole('checkbox').count())await panel.getByRole('checkbox').check()
  await panel.getByRole('button',{name:/确认第 .* 版并执行/}).click()
  await panel.getByRole('heading',{name:'已确认本版',exact:true}).waitFor()
  appendFileSync('.venv/g4-confirmations.jsonl',JSON.stringify({task,case:run.case,via:'frontend',confirmed_at:new Date().toISOString()})+'\n')
  console.log(JSON.stringify({task,confirmed_in_frontend:true}))
}finally{await browser.close()}
