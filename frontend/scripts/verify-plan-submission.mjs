import { readFileSync, appendFileSync } from 'node:fs'
import { chromium } from 'playwright-core'
const settings=Object.fromEntries(readFileSync('.env','utf8').split(/\r?\n/).map(s=>s.match(/^\s*([^#=\s]+)\s*=\s*(.*)$/)).filter(Boolean).map(m=>[m[1],m[2].trim().replace(/^(["'])(.*)\1$/,'$2')]))
const browser=await chromium.launch({channel:'msedge',headless:true})
try {
  const page=await browser.newPage({viewport:{width:1366,height:768}})
  const investigation='inv_01M9B6A6X8WT0E11MZ8VJNZYMN'
  await page.goto(`http://127.0.0.1:5190/#/reports/${investigation}`)
  await page.getByLabel('邮箱').fill('analyst@sense2act.local')
  await page.getByLabel('密码').fill(settings.SEED_ANALYST_PASSWORD)
  await page.getByRole('button',{name:'登录',exact:true}).click()
  const instruction='请整理官方视频的设备端和离线运行历史表述，起草内部资料归档事项。明确当前设备和账号可用性未知，附原文依据，提交前让我确认。'
  await page.getByText('希望 Agent 完成什么',{exact:true}).locator('..').locator('textarea').fill(instruction)
  await page.getByRole('button',{name:'交给 Agent 规划',exact:true}).click()
  const card=page.locator('.execution-card').filter({has:page.locator('.execution-instruction',{hasText:instruction})}).first()
  await card.getByRole('heading',{name:'草稿待确认',exact:true}).waitFor({timeout:180000})
  const task=await card.getAttribute('data-task-id')
  appendFileSync('.venv/g4-planning-runs.jsonl',JSON.stringify({case:'frontend-history',execution_id:task,investigation_id:investigation})+'\n')
  console.log(JSON.stringify({task,frontend_goal_to_automatic_draft:true}))
}finally{await browser.close()}
