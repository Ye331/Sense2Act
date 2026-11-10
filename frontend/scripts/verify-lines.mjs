// 证据链线条回归验收(线条修正方案 20261110 §五,入仓防回归)。
// 驱动:playwright-core + 本机 Edge(channel:'msedge',不下载浏览器)。
// 目标:dev server 免登录壳 chain.html(vite dev 直出,public/ 映射根,
// ?src=./demo.web.json 深链直开);忻州 r1 件经隐藏 file input 上传喂入。
// 五断言:
//   1 起笔水平率 = 100%(每条边 path 前两点 dy=0——position 透传契约)
//   2 边可见数 = 预期(demo 40 / 忻州 41,同源边默认收起)+ 长线 zIndex 压卡抽样
//   3 折返边竖缝不挤(同列边分道:任意两折返边竖缝 x 距 ≥12px 或 y 区间不相交)
//   4 标签贴合(标签中心到全部边折线最近距离 <8px)
//   5 hover 邻域(hover 边加粗 +0.8,邻边 opacity=0.45,无关边保持原样)
// 用法:npm run verify:lines [-- --xinzhou <path-to-xinzhou.web.json>]
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { setTimeout as sleep } from 'node:timers/promises'
import { chromium } from 'playwright-core'

const PORT = 5197                      // 避开 docker 全栈容器占用段(5190+,见 8fc3fde 注)
const BASE = `http://127.0.0.1:${PORT}`
const args = process.argv.slice(2)
const xinzhouIdx = args.indexOf('--xinzhou')
const XINZHOU = xinzhouIdx >= 0 ? args[xinzhouIdx + 1] : null

let failures = 0
const ok = (cond, label) => {
  console.log(`${cond ? 'PASS' : 'FAIL'}  ${label}`)
  if (!cond) failures++
}

// ── path 几何解析 ───────────────────────────────────────────
/** d 字符串 → 点序(M/L 终点 + Q 控制点与终点;足够回归判定精度) */
function parsePathD(d) {
  const pts = []
  const re = /([MLQ])\s*([\d.eE+-]+)[ ,]+([\d.eE+-]+)/g
  let m
  while ((m = re.exec(d))) pts.push([Number(m[2]), Number(m[3])])
  return pts
}
/** 竖直段:[x, y0, y1](相邻点 x 相同) */
function vSegs(pts) {
  const segs = []
  for (let i = 1; i < pts.length; i++) {
    if (Math.abs(pts[i][0] - pts[i - 1][0]) < 0.01 && Math.abs(pts[i][1] - pts[i - 1][1]) > 1) {
      segs.push([pts[i][0], Math.min(pts[i][1], pts[i - 1][1]), Math.max(pts[i][1], pts[i - 1][1])])
    }
  }
  return segs
}
function rectsOverlap(a0, a1, b0, b1) { return Math.min(a1, b1) - Math.max(a0, b0) > 1 }

async function assertAll(page, { expectedEdges, labelPrefix }) {
  // 1 起笔水平率 = 100%(d 解析全在 node 侧——$$eval 浏览器上下文不可见 node 函数)
  const ds = await page.$$eval('.react-flow__edge path.react-flow__edge-path', els => els.map(p => p.getAttribute('d')))
  let horiz = 0
  for (const d of ds) {
    const pts = parsePathD(d)
    if (pts.length >= 2 && Math.abs(pts[1][1] - pts[0][1]) < 0.01) horiz++
  }
  ok(horiz === ds.length && ds.length > 0, `${labelPrefix} 起笔水平率 ${horiz}/${ds.length} = 100%`)
  // 2 边可见数 = 预期;长线 zIndex 压卡抽样(xyflow v12 每边独立 svg,zIndex 写在 svg 上)
  const visibles = await page.$$eval('.react-flow__edge path.react-flow__edge-path', els =>
    els.filter(p => { const o = p.style.opacity; return !o || Number(o) > 0.05 }).length)
  ok(visibles === expectedEdges, `${labelPrefix} 边可见数 ${visibles} = 预期 ${expectedEdges}`)
  const zTops = await page.$$eval('.react-flow__edge', els => els.filter(e => (e.closest('svg')?.style.zIndex || '') === '1').length)
  ok(zTops > 0, `${labelPrefix} 长线压卡 zIndex=1 边数 ${zTops} > 0`)
  // 3 折返边竖缝不挤:折返边 = 进段左向(path 终点 x < 起点 x,同列短边/同源边形态;
  //   相邻列短边 midX 天然贴近源侧,不能按出段长度判)。Q 圆角伪段按 x 合并,
  //   每边每竖缝取 y 区间并集;任意两边竖缝 x 距 <12px 且 y 区间相交 = 违规
  const turns = []
  for (const d of ds) {
    const pts = parsePathD(d)
    if (pts.length < 4 || pts[pts.length - 1][0] >= pts[0][0]) continue
    const byX = new Map()
    for (const [x, y0, y1] of vSegs(pts)) {
      const k = x.toFixed(1)
      const prev = byX.get(k)
      byX.set(k, prev ? [Math.min(prev[0], y0), Math.max(prev[1], y1)] : [y0, y1])
    }
    for (const v of byX.values()) turns.push(v)
  }
  let crowd = 0
  for (let i = 0; i < turns.length; i++) {
    for (let j = i + 1; j < turns.length; j++) {
      const [xa, ya0, ya1] = turns[i]; const [xb, yb0, yb1] = turns[j]
      if (Math.abs(xa - xb) < 12 && rectsOverlap(ya0, ya1, yb0, yb1)) crowd++
    }
  }
  ok(crowd === 0, `${labelPrefix} 折返边竖缝拥挤对 ${crowd} = 0(共 ${turns.length} 条折返竖缝)`)
  // 4 标签贴合:标签中心到任一边折线最近距离 <8px(CTM 系数浏览器侧取,node 侧变换)
  const labels = await page.$$eval('.chain-rel-label', els => els.map(el => {
    const r = el.getBoundingClientRect()
    return { x: r.left + r.width / 2, y: r.top + r.height / 2 }
  }))
  const linePts = await page.$$eval('.react-flow__edge path.react-flow__edge-path', els => els.map(p => {
    const ctm = p.ownerSVGElement.getScreenCTM()
    return { d: p.getAttribute('d'), ctm: ctm ? { a: ctm.a, b: ctm.b, c: ctm.c, d: ctm.d, e: ctm.e, f: ctm.f } : null }
  }))
  const toScreen = (x, y, m) => [m.a * x + m.c * y + m.e, m.b * x + m.d * y + m.f]
  const polys = linePts.map(({ d, ctm }) => ctm ? parsePathD(d).map(([x, y]) => toScreen(x, y, ctm)) : [])
  let worst = 0
  for (const lb of labels) {
    let best = Infinity
    for (const poly of polys) {
      for (let i = 1; i < poly.length; i++) {
        const [x1, y1] = poly[i - 1]; const [x2, y2] = poly[i]
        const t = Math.max(0, Math.min(1, ((lb.x - x1) * (x2 - x1) + (lb.y - y1) * (y2 - y1)) / ((x2 - x1) ** 2 + (y2 - y1) ** 2 || 1)))
        best = Math.min(best, Math.hypot(lb.x - (x1 + t * (x2 - x1)), lb.y - (y1 + t * (y2 - y1))))
      }
    }
    worst = Math.max(worst, best)
  }
  ok(labels.length > 0 && worst < 8, `${labelPrefix} 标签 ${labels.length} 个,最大偏离 ${worst.toFixed(2)}px < 8px`)
}

// ── 主流程 ──────────────────────────────────────────────────
// 直接 spawn vite 的 js 入口(绕开 npm/cmd shell,Windows bash 环境取不到 cmd.exe)
const FRONTEND_ROOT = fileURLToPath(new URL('..', import.meta.url))
const server = spawn(process.execPath, ['node_modules/vite/bin/vite.js', '--port', String(PORT), '--strictPort', '--host', '127.0.0.1', '--configLoader', 'runner'], {
  cwd: FRONTEND_ROOT,
  stdio: 'pipe',
})
server.on('error', err => { console.error('FAIL  dev server 启动失败:', err.message); process.exit(1) })
let serverOut = ''
server.stdout.on('data', c => { serverOut += c })
server.stderr.on('data', c => { serverOut += c })
try {
  let up = false
  for (let i = 0; i < 120 && !up; i++) {
    await sleep(500)
    up = await fetch(`${BASE}/chain.html`).then(r => r.ok).catch(() => false)
  }
  if (!up) { console.error('FAIL  dev server 未就绪\n' + serverOut.slice(-2000)); process.exit(1) }
  console.log(`dev server 就绪 ${BASE}`)

  const browser = await chromium.launch({ channel: 'msedge', headless: true })
  const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } })

  // demo 基线:深链 ?src=./demo.web.json(同源 fetch,顺带回归深链通道)
  await page.goto(`${BASE}/chain.html?src=./demo.web.json`)
  await page.waitForSelector('.react-flow__edge', { timeout: 30000 })
  await sleep(800)   // fitView 动画落定
  await assertAll(page, { expectedEdges: 40, labelPrefix: 'demo' })

  // 分道大样:开启「同源边」开关,ev→ev 同列折返边 ×4 入场(连前提 ×1 = 5 条折返边,
  // 分道表 4 道全启用)——这是 F2 的真考验场
  await page.locator('label.chain-check', { hasText: '同源边' }).locator('input').check()
  await sleep(500)
  await assertAll(page, { expectedEdges: 44, labelPrefix: 'demo+同源' })
  await page.locator('label.chain-check', { hasText: '同源边' }).locator('input').uncheck()
  await sleep(400)

  // 5 hover 邻域:取一条「印证」边(弱语义,邻域/加粗/标签联动全覆盖)。
  // 触发用派发 mouseover(React 合成 onMouseEnter=委托 over/out 模拟)——不用真实
  // mouse.move:长线 interaction 捕获带宽 20px 且 z=1 压节点,几何落点会被抢(实测坑)
  const payload = await fetch(`${BASE}/demo.web.json`).then(r => r.json())
  const hoverEdge = payload.edges.find(e => e.relation_type === '印证') ?? payload.edges[0]
  const before = await page.$eval(`.react-flow__edge[data-id="${hoverEdge.id}"] path.react-flow__edge-path`, p => ({
    w: Number(p.style.strokeWidth || 0), o: p.style.opacity || '',
  }))
  await page.$eval(`.react-flow__edge[data-id="${hoverEdge.id}"]`, el => {
    const t = el.querySelector('path.react-flow__edge-interaction') ?? el.querySelector('path.react-flow__edge-path')
    t.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }))
  })
  await sleep(300)
  const nbr = new Set(payload.edges.filter(e => e.id !== hoverEdge.id && (e.source === hoverEdge.source || e.target === hoverEdge.target || e.source === hoverEdge.target || e.target === hoverEdge.source)).map(e => e.id))
  const after = await page.$$eval('.react-flow__edge path.react-flow__edge-path', (els, hv) =>
    els.map(p => ({ id: p.closest('.react-flow__edge').getAttribute('data-id'), w: Number(p.style.strokeWidth || 0), o: p.style.opacity || '' })), hoverEdge.id)
  let nbrOk = 0, nbrBad = 0, otherBad = 0
  for (const e of after) {
    if (e.id === hoverEdge.id) continue
    const prev = before
    if (nbr.has(e.id)) { (e.o === '0.45' ? nbrOk++ : nbrBad++) }
    else if (e.o && e.o !== prev.o && e.o !== '0.55' && e.o !== '0.4') otherBad++   // 无关边只许保持原样(longHaul 0.55 / dim 0.4)
  }
  ok(nbrBad === 0, `hover 邻边 opacity=0.45:不符 ${nbrBad} 处`)
  ok(otherBad === 0, `hover 无关边保持原样:被动过的 ${otherBad} 处`)
  const hoverPath = after.find(e => e.id === hoverEdge.id)
  ok(Math.abs(hoverPath.w - (before.w + 0.8)) < 0.05, `hover 边加粗 ${before.w}→${hoverPath.w}(+0.8)`)
  const labelShown = await page.$$eval('.chain-rel-label', els => els.length)
  ok(labelShown >= 4, `hover 后标签浮现(邻边标签联动)共 ${labelShown} 个`)
  // 移出恢复:对称 dispatch mouseout(真实 mouse.move 不产生对 dispatch 进入元素的
  // mouseout——浏览器层面指针从未在其上,实测坑)
  await page.$eval(`.react-flow__edge[data-id="${hoverEdge.id}"]`, el => {
    const t = el.querySelector('path.react-flow__edge-interaction') ?? el.querySelector('path.react-flow__edge-path')
    t.dispatchEvent(new MouseEvent('mouseout', { bubbles: true }))
  })
  await sleep(300)
  const restored = await page.$eval(`.react-flow__edge[data-id="${hoverEdge.id}"] path.react-flow__edge-path`, p => Number(p.style.strokeWidth || 0))
  ok(Math.abs(restored - before.w) < 0.05, `移出恢复 strokeWidth ${restored} = ${before.w}`)

  // 忻州 r1 基线(可选):隐藏 file input 上传——长链形态 + 分道大样
  if (XINZHOU) {
    await page.setInputFiles('input[type="file"]', XINZHOU)
    await page.waitForSelector('.react-flow__edge', { timeout: 30000 })
    await sleep(800)
    await assertAll(page, { expectedEdges: 41, labelPrefix: '忻州r1' })
  }

  await browser.close()
  console.log(failures === 0 ? '\n全部通过' : `\n${failures} 项失败`)
} finally {
  server.kill()
  if (process.platform === 'win32') spawn('taskkill', ['/pid', String(server.pid), '/T', '/F'], { shell: false, stdio: 'ignore' })
}
process.exit(failures === 0 ? 0 : 1)
