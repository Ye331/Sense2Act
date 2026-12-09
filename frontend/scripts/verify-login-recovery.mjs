import {readFileSync} from 'node:fs'
import {chromium} from 'playwright-core'
const settings=Object.fromEntries(readFileSync('.env','utf8').split(/\r?\n/).map(s=>s.match(/^\s*([^#=\s]+)\s*=\s*(.*)$/)).filter(Boolean).map(m=>[m[1],m[2].trim().replace(/^(["'])(.*)\1$/,'$2')]))
const browser=await chromium.launch({channel:'msedge',headless:true})
try {
 const page=await browser.newPage()
 await page.goto('http://127.0.0.1:5190/#/demo')
 await page.getByLabel('邮箱').fill('analyst@sense2act.local')
 await page.getByLabel('密码').fill(settings.SEED_ANALYST_PASSWORD)
 await page.getByRole('button',{name:'登录',exact:true}).click()
 await page.getByRole('heading',{name:'演示工作台',exact:true}).waitFor()
 await page.route('**/api/v1/users/me',route=>route.abort('failed'))
 await page.reload()
 await page.getByRole('button',{name:'登录',exact:true}).waitFor()
 if(!await page.evaluate(()=>Boolean(localStorage.getItem('sense2act.token'))))throw new Error('Transient network error erased login')
 await page.unroute('**/api/v1/users/me')
 await page.reload()
 await page.getByRole('heading',{name:'演示工作台',exact:true}).waitFor()
 await page.route('**/api/v1/users/me',route=>route.fulfill({status:401,contentType:'application/json',body:JSON.stringify({code:40101,message:'登录已过期',data:null})}))
 await page.reload()
 await page.getByRole('button',{name:'登录',exact:true}).waitFor()
 if(await page.evaluate(()=>Boolean(localStorage.getItem('sense2act.token'))))throw new Error('Actual unauthorized response did not clear login')
 console.log('transient_failure_preserves_login_and_actual_401_clears_login=true')
}finally{await browser.close()}
