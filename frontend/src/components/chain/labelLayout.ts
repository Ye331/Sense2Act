// P1 标签避让引擎(施工单 20261110 §三.P1):纯函数,确定性(候选序固定 + 碰撞集
// 遍历按 id 序),同输入同输出。只动标签的「沿线位置」,不动数据契约/三态/关系语义。
//
// 核心取舍:折线几何复现用 buildRelPath(点序列唯一来源),但卡高无固定值(内容决定,
// 实测 fact 52~88px)——若 labelLayout 输出绝对坐标,卡高估算偏差会让标签偏离真实
// 折线,断言④「贴线 <8px」必回退。故本引擎只输出 (t, dy):t=沿线弧长参数(主控避让,
// 标签沿线移动),dy 恒 0;贴线由 ChainRelEdge 用真实 points + pointAt(t) 保证。
// 避让决策用估算卡高(偏保守覆盖真实卡),判定「不压卡」是安全的(估算矩形 ⊇ 真实卡)。

import { buildRelPath, pointAt, CARD_W, CARD_H } from './chainLayout'
import type { Pt } from './chainLayout'
import { Position } from '@xyflow/react'
import type { LaneId } from '../../types/chainWeb'
const LABEL_H = 16        // 实测 .chain-rel-label offsetHeight
const LABEL_PAD = 14      // padding 0 6px×2 + border 1px×2
// 强语义优先级:反证 > 直接证明 > 时效更新;弱语义(印证/佐证/传导/前提)排其后(=3)
const STRONG_PRIORITY: Record<string, number> = { '反证': 0, '直接证明': 1, '时效更新': 2 }

export interface LabelPos { t: number; dy: number }
export interface LabelPlacement { pos: Map<string, LabelPos>; conflicts: string[] }
export interface LabelEdge {
  id: string; source: string; target: string; relation: string; weak: boolean; xTurn?: number
  /** P2a 端口 Handle top(px,相对卡顶,基准=估算卡高中点;溢出扇出可越出卡体) */
  sOff: number
  tOff: number
  /** P2a 目标接卡侧:同列折返边(前提/同源共据)走卡右侧,其余走左侧 */
  tSide: 'left' | 'right'
}
export interface NodeGeom { x: number; y: number; lane: LaneId }

/** 标签宽:实测校准——直接证明(4字)=58 / 反证(2字)=36,即 字数×11 + 14(padding+border) */
function labelWidth(text: string): number {
  return text.length * 11 + LABEL_PAD
}

function rectsHit(a: number[], b: number[]): boolean {
  return Math.min(a[2], b[2]) - Math.max(a[0], b[0]) > 1 && Math.min(a[3], b[3]) - Math.max(a[1], b[1]) > 1
}

/** 线段×矩形相交(Liang-Barsky);rect=[left,top,right,bottom] */
function segHitsRect(x1: number, y1: number, x2: number, y2: number, r: number[]): boolean {
  let t0 = 0, t1 = 1
  const dx = x2 - x1, dy = y2 - y1
  const sides = [[-dx, x1 - r[0]], [dx, r[2] - x1], [-dy, y1 - r[1]], [dy, r[3] - y1]]
  for (const [p, q] of sides) {
    if (p === 0) { if (q < 0) return false; continue }
    const t = q / p
    if (p < 0) { if (t > t1) return false; if (t > t0) t0 = t }
    else { if (t < t0) return false; if (t < t1) t1 = t }
  }
  return true
}

/** 候选 t:每段 0.05~0.95 弧长采样 + 整体中点(P2a 加密:扇出根区 15 条 x 相邻边
 *  标签需沿 y 密集错开,粗档候选找不到已放置标签间的空隙;5% 步进常规折线 3 段→
 *  55 候选,毫秒级仍充裕) */
function candidateTs(points: Pt[]): number[] {
  const segLens: number[] = []
  let total = 0
  for (let i = 1; i < points.length; i++) {
    const d = Math.hypot(points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1])
    segLens.push(d)
    total += d
  }
  if (total === 0) return [0.5]
  const ts = new Set<number>()
  let acc = 0
  for (let i = 0; i < segLens.length; i++) {
    const s = acc / total
    acc += segLens[i]
    const e = acc / total
    for (let k = 1; k < 20; k++) ts.add(Number((s + (e - s) * (k / 20)).toFixed(4)))
  }
  ts.add(0.5)
  return [...ts].sort((a, b) => a - b)
}

export function labelPlacement(
  edges: LabelEdge[],
  nodeGeom: Map<string, NodeGeom>,
): LabelPlacement {
  // 1. 复现折线 + 候选 t + 标签宽
  const geoms = edges.map(e => {
    const s = nodeGeom.get(e.source)
    const t = nodeGeom.get(e.target)
    if (!s || !t) return null
    // P2a:锚点=行顶+端口 Handle top(sOff/tOff 含估算卡高中点基准)。Handle 渲染位
    // (ChainNodes style top)用同一数值 → 真实折线 ≡ 本函数复现折线,避让判定精确;
    // 贴合另由 ChainRelEdge 真实 points 保证(双保险,断言④)。
    const sx = s.x + CARD_W, sy = s.y + e.sOff
    const tx = e.tSide === 'right' ? t.x + CARD_W : t.x
    const ty = t.y + e.tOff
    const { points } = buildRelPath(sx, sy, Position.Right, tx, ty, e.tSide === 'right' ? Position.Right : Position.Left, e.xTurn)
    const priority = STRONG_PRIORITY[e.relation] ?? 3
    return { id: e.id, relation: e.relation, weak: e.weak, priority, points, ts: candidateTs(points), w: labelWidth(e.relation) }
  }).filter((g): g is NonNullable<typeof g> => g !== null)

  // 2. 所有节点卡片矩形(标签要避开任一卡,不只端点卡)。
  //    卡高估算有已知离群(忻州 source 实测 ~118 > est 96,P1「偏保守覆盖」对该值失效):
  //    向下单侧扩 24px(卡顶由行位固定、内容向下生长,误差单侧),保「估算 ⊇ 真实卡」,
  //    消灭 est 判 clear / 实撞 的假清(实测 ② 1 例「直接证明」×E2 即此窗)
  const CARD_H_SLACK = 24
  const nodeRects: number[][] = []
  for (const g of nodeGeom.values()) nodeRects.push([g.x, g.y, g.x + CARD_W, g.y + CARD_H[g.lane] + CARD_H_SLACK])

  // 3. 排序:强语义优先级 → 边 id(确定性)
  geoms.sort((a, b) => a.priority - b.priority || a.id.localeCompare(b.id))

  // 4. 贪心放置:每边选代价最小候选;C = 2000·N_node + 800·N_label + 200·N_edge
  //    (N_node=压节点次数 / N_label=压已放置标签次数 / N_edge=压其他边次数;
  //    N_edge 排除所属边——标签贴线天然与所属边相交不算压边)。
  //    P2a 端口锚估算中点后渲染几何 ≡ 估算几何,判定精确。N_node 权重 1000→2000
  //    (P2a 实测改):扇区 15 条 x 相邻边标签装箱时,「压 1 卡」(1000)曾输给
  //    「挤 2 标签」(800×2)致标签压卡——压卡改为绝对最后手段,宁挤标签不压卡。
  const pos = new Map<string, LabelPos>()
  const conflicts: string[] = []
  const placed: number[][] = []
  for (const g of geoms) {
    let bestT = 0.5, bestCost = Infinity, bestHard = 0
    for (const t of g.ts) {
      const { x, y } = pointAt(g.points, t)
      const rect = [x - g.w / 2, y - LABEL_H / 2, x + g.w / 2, y + LABEL_H / 2]
      let nNode = 0
      for (const nr of nodeRects) if (rectsHit(rect, nr)) nNode++
      let nLabel = 0
      for (const pr of placed) if (rectsHit(rect, pr)) nLabel++
      let nEdge = 0
      for (const other of geoms) {
        if (other.id === g.id) continue
        let hit = false
        for (let i = 1; i < other.points.length; i++) {
          if (segHitsRect(other.points[i - 1][0], other.points[i - 1][1], other.points[i][0], other.points[i][1], rect)) { hit = true; break }
        }
        if (hit) nEdge++
      }
      const cost = 2000 * nNode + 800 * nLabel + 200 * nEdge
      if (cost < bestCost) { bestCost = cost; bestT = t; bestHard = nNode + nLabel }
    }
    pos.set(g.id, { t: bestT, dy: 0 })
    const { x, y } = pointAt(g.points, bestT)
    placed.push([x - g.w / 2, y - LABEL_H / 2, x + g.w / 2, y + LABEL_H / 2])
    // 强语义边避让失败不隐藏(纪律:省略显式呈现,不静默裁剪),注入 conflict 供统计条注记。
    // 「失败」只数硬碰撞(压节点/压标签,与转正断言①②同口径);纯压边(线×标签,密集扇区
    // 不可避免)是软代价不算失败。
    if (bestHard > 0 && !g.weak) conflicts.push(g.id)
  }
  return { pos, conflicts }
}
