import { readFileSync,writeFileSync } from 'node:fs'
import { chromium } from 'playwright-core'
const settings=Object.fromEntries(readFileSync('.env','utf8').split(/\r?\n/).map(line=>line.match(/^\s*([^#=\s]+)\s*=\s*(.*)$/)).filter(Boolean).map(m=>[m[1],m[2].trim().replace(/^(["'])(.*)\1$/,'$2')]))
const report=process.argv[2]||'rep_01M9B6TJA6V66HDJEZ5C6S31Q7'
const browser=await chromium.launch({channel:'msedge',headless:true})
try {
  const page=await browser.newPage({viewport:{width:1366,height:768}})
  page.setDefaultTimeout(120000)
  await page.goto('http://127.0.0.1:5190/#/demo')
  await page.getByLabel('邮箱').fill('analyst@sense2act.local');await page.getByLabel('密码').fill(settings.SEED_ANALYST_PASSWORD)
  await page.getByRole('button',{name:'登录',exact:true}).click()
  await page.getByRole('heading',{name:'演示工作台',exact:true}).waitFor()
  await page.getByLabel('关联视频核验的调查报告').selectOption(report)
  for(const width of [1366,1920]) {
    await page.setViewportSize({width,height:width===1366?768:1080})
    const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2)
    if(overflow)throw new Error('Demo horizontal overflow')
    await page.screenshot({path:`.venv/demo-workbench-${width}.png`})
  }
  await page.getByText('提交视频进行核验',{exact:true}).click()
  const run=Date.now()
  for(const [label,file,reference,expected] of [
    ['校准素材 · 同一文件','reference.mp4','reference.mp4','与参考文件逐字节一致'],
    ['校准素材 · 画面修改','edited.mp4','reference.mp4','发现差异，需复核'],
    ['校准素材 · 音轨修改','audio-edited.mp4','reference.mp4','发现差异，需复核'],
    ['Apple 官方视频分析副本 · 原视频61–69秒 · 未鉴伪','apple-61-69.mp4',null,'依据不足，保持未知']]) {
    const title=`${label} · ${run}`
    await page.getByLabel('核验标题',{exact:true}).fill(title)
    await page.getByLabel('待核视频',{exact:true}).setInputFiles(`.venv/media-demo/${file}`)
    await page.getByLabel('参考视频（可选）',{exact:true}).setInputFiles(reference?[`.venv/media-demo/${reference}`]:[])
    await page.getByRole('button',{name:'开始核验',exact:true}).click()
    const card=page.locator('.media-result').filter({hasText:title})
    await card.getByText(expected,{exact:true}).waitFor()
    await card.getByText('深伪鉴定：未检查',{exact:false}).waitFor()
    console.log(`media_ui_case=${label} result=${expected}`)
    if(file==='edited.mp4') {
      const style=await page.addStyleTag({content:'.topbar{visibility:hidden!important}'})
      await card.screenshot({path:'.venv/media-difference-preview.png'})
      await style.evaluate(node=>node.remove())
    }
  }
  await page.reload()
  await page.getByLabel('关联视频核验的调查报告').selectOption(report)
  await page.locator('.media-result').filter({hasText:String(run)}).first().waitFor()
  await page.getByText('提交视频进行核验',{exact:true}).click()
  writeFileSync('.venv/media-demo/invalid.mp4','invalid-video-calibration')
  await page.getByLabel('核验标题',{exact:true}).fill(`无效媒体拒绝验证 · ${run}`)
  await page.getByLabel('待核视频',{exact:true}).setInputFiles('.venv/media-demo/invalid.mp4')
  await page.getByRole('button',{name:'开始核验',exact:true}).click()
  await page.locator('.execution-notice').filter({hasText:`无效媒体拒绝验证 · ${run}`}).filter({hasText:'处理失败，结果未知'}).waitFor()
  console.log('invalid_media_failed_closed=true')
  console.log('media_upload_process_persist_reload=true')
} finally {await browser.close()}
