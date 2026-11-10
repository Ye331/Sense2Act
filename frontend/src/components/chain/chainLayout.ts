// 五泳道确定性布局:position_hint('泳道:三位序号')→ xyflow 坐标。
// 同输入同输出;折叠节点照常占位(视觉淡化),不用力导向随机布局。
import type { Edge, Node, Position } from '@xyflow/react'
import type { ChainWebPayload, ChainWebNode, LaneId } from '../../types/chainWeb'
import { labelPlacement } from './labelLayout'

export const LANES: LaneId[] = ['source', 'fact', 'verification', 'reasoning', 'conclusion']

const COL_W = 300
const HEAD_H = 64
// 各泳道行距(节点卡高不一,按泳道取保守值防重叠)
const ROW_H: Record<LaneId, number> = { source: 170, fact: 150, verification: 132, reasoning: 190, conclusion: 210 }

// ── 线条修正(方案 20261110 §F2)─────────────────────────────
// 列间通道 = 卡右缘(col*300+278)到邻列卡左缘(col*300+322),空隙 44px;
// 通道中心距卡右缘 22px((COL_W-卡宽 256)/2),ChainRelEdge 折返竖缝以此为基准。
export const TURN_INSET = 22
// 同列短边(前提/同源共据)循环映射的分道偏移表:竖缝落 [282,318] 通道内
// (不进任何卡片),相邻道距 12px,容 4 道;>4 条循环复用(确定性)
export const LANE_OFFSET_TABLE = [-18, -6, 6, 18]

/** 自定义节点携带的数据(xyflow 要求 Record<string, unknown>) */
export interface ChainNodeData extends Record<string, unknown> {
  chain: ChainWebNode
}

export interface ChainViewOptions {
  hiddenLanes: Set<LaneId>
  /** '' = 不筛状态 */
  statusFilter: string
  /** 搜索 gist/label/title/num,空串=不搜 */
  query: string
  /** true = 折叠节点也隐藏 */
  hideCollapsed: boolean
  /** true = 显示「同源共据」边(转载折算注记,默认隐藏=降噪大头) */
  showSameRoot: boolean
}

/** 强语义边:标签常显(直接证明/反证/时效更新=会改变结论的信号) */
const STRONG_RELATIONS = new Set(['直接证明', '反证', '时效更新'])

/** 筛选只改视图不删 JSON 材料(方案 §3.4) */
function passesFilter(n: ChainWebNode, o: ChainViewOptions, haystack: string): boolean {
  if (o.hiddenLanes.has(n.type)) return false
  if (o.hideCollapsed && n.collapsed) return false
  if (o.statusFilter && n.status !== o.statusFilter) return false
  if (o.query && !haystack.includes(o.query.toLowerCase())) return false
  return true
}

export interface ChainGraph {
  nodes: Node<ChainNodeData>[]
  edges: Edge[]
  /** id→节点,供路径高亮反查 */
  byId: Map<string, ChainWebNode>
  /** 因泳道隐藏而被裁的跨泳道边数(显式注记用,不静默) */
  clippedByLane: number
  /** 因「同源边」开关关闭而被裁的同源边数 */
  clippedSameRoot: number
}

export function buildChainGraph(payload: ChainWebPayload, opts: ChainViewOptions): ChainGraph {
  const byId = new Map(payload.nodes.map(n => [n.id, n]))
  // 搜索haystack:节点自身 + 关联 claim/evidence 文本,搜得到才显示
  const claimText = new Map<string, string>()
  for (const c of payload.claims) claimText.set(`cl:${c.claim_id}`, `${c.gist} ${c.label} ${c.text} ${c.draft_id} ${c.entities.join(' ')}`.toLowerCase())
  const evText = new Map<string, string>()
  for (const e of payload.evidence) evText.set(`ev:${e.evidence_id}`, `${e.title} ${e.excerpt} ${e.num} ${e.platform ?? ''} ${e.lineage_root}`.toLowerCase())

  const visible = payload.nodes.filter(n => {
    if (!passesFilter(n, opts, `${n.label} ${n.num}`.toLowerCase())) return false
    const hay = n.type === 'fact' || n.type === 'conclusion' ? `${n.label} ${n.num} ${claimText.get(n.id) ?? ''}` : n.type === 'source' ? `${n.label} ${n.num} ${evText.get(n.id) ?? ''}` : `${n.label} ${n.num}`
    return !opts.query || hay.toLowerCase().includes(opts.query.toLowerCase())
  })
  const visibleIds = new Set(visible.map(n => n.id))

  // 泳道内行位拓扑对齐(barycenter 启发式,2026-11-10 交叉治理):
  // 初始序=position_hint 入账序;两轮前后向迭代,每节点按可见邻接对端位置均值重排。
  // 排序键 (bary, hint) 全确定,同输入同输出;无边节点排尾保原序(不动悬空件)。
  const laneOrder: Record<string, string[]> = {}
  const nodePos = new Map<string, number>()
  const nodeHint = new Map<string, number>()
  for (const lane of LANES) {
    const arr = visible.filter(n => n.type === lane).sort((a, b) => a.position_hint.localeCompare(b.position_hint))
    laneOrder[lane] = arr.map(n => n.id)
    arr.forEach((n, i) => { nodePos.set(n.id, i); nodeHint.set(n.id, Number(n.position_hint.split(':')[1]) || 0) })
  }
  const adj = new Map<string, string[]>()
  for (const e of payload.edges) {
    if (e.relation_type === '同源共据') continue   // 折算注记线,不参与拓扑排序
    if (!visibleIds.has(e.source) || !visibleIds.has(e.target)) continue
    const s = adj.get(e.source) ?? []
    s.push(e.target)
    adj.set(e.source, s)
    const t = adj.get(e.target) ?? []
    t.push(e.source)
    adj.set(e.target, t)
  }
  const bary = (id: string): number => {
    const ps = (adj.get(id) ?? []).map(p => nodePos.get(p)).filter((v): v is number => v !== undefined)
    return ps.length ? ps.reduce((a, b) => a + b, 0) / ps.length : Number.POSITIVE_INFINITY
  }
  for (let round = 0; round < 2; round++) {
    for (const lane of round % 2 === 0 ? LANES : [...LANES].reverse()) {
      const arr = laneOrder[lane]
      arr.sort((a, b) => {
        const [ba, bb] = [bary(a), bary(b)]
        if (ba !== bb) return ba - bb
        return (nodeHint.get(a) ?? 0) - (nodeHint.get(b) ?? 0)
      })
      arr.forEach((id, i) => nodePos.set(id, i))
    }
  }

  // 泳道头(不可选中/拖动,zIndex 底)+ 节点:坐标在 barycenter 排序后统一回填
  const nodes: Node<ChainNodeData>[] = visible.map(n => ({
    id: n.id,
    type: n.type,
    position: { x: 0, y: 0 }, // 占位,下方统一回填
    data: { chain: n },
    draggable: false,
  }))
  const nodeById = new Map(nodes.map(n => [n.id, n]))
  for (const lane of LANES) {
    const col = LANES.indexOf(lane)
    laneOrder[lane].forEach((id, i) => {
      const n = nodeById.get(id)
      if (n) n.position = { x: col * COL_W + 22, y: HEAD_H + 28 + i * ROW_H[lane] }
    })
  }
  const laneHeads: Node<ChainNodeData>[] = payload.layers
    .filter(l => !opts.hiddenLanes.has(l.id))
    .map(l => ({
      id: `head:${l.id}`,
      type: 'laneHeader' as const,
      position: { x: LANES.indexOf(l.id) * COL_W + 22, y: 0 },
      data: { chain: { id: `head:${l.id}`, type: l.id, label: l.label, status: '', position_hint: '', collapsed: false, provenance_ids: [], detail_ref: '', num: '', lineage_root: '', sub_type: '' }, description: l.description },
      draggable: false,
      selectable: false,
      deletable: false,
    }))

  // 裁边计数(显式注记,不静默——方案 §五 "永远显示省略数量"):
  // 先按同源开关裁,再按两端可见裁;两段各记各的数
  let clippedSameRoot = 0
  const afterSameRoot = opts.showSameRoot ? payload.edges : payload.edges.filter(e => {
    if (e.relation_type === '同源共据') { clippedSameRoot++; return false }
    return true
  })
  const visibleFinal = afterSameRoot.filter(e => visibleIds.has(e.source) && visibleIds.has(e.target))
  const clippedByLane = afterSameRoot.length - visibleFinal.length

  // F2 同列边分道(线条修正方案 20261110 §F2):source/target 同泳道的短边折返时
  // 共用源卡右缘通道,竖缝依次错开,互不重叠、不进卡片。分组=(源泳道,目标泳道),
  // 组内按边 id 排序后贪心分道——行位区间与已分道边不相交的复用同道(视觉无叠),
  // 相交才占新道;4 道全占用时按已分数循环兜底(确定性:id 序+固定表)。
  const sameLaneGroups = new Map<string, Array<{ id: string; source: string; target: string }>>()
  for (const e of visibleFinal) {
    const st = byId.get(e.source)?.type
    const tt = byId.get(e.target)?.type
    if (st && tt && st === tt) {
      const key = `${st}|${tt}`
      const list = sameLaneGroups.get(key) ?? []
      list.push({ id: e.id, source: e.source, target: e.target })
      sameLaneGroups.set(key, list)
    }
  }
  const laneY = (nodeId: string, lane: string): [number, number] | null => {
    const pos = nodePos.get(nodeId)
    if (pos === undefined) return null
    const y = HEAD_H + 28 + pos * (ROW_H[lane as LaneId] ?? 150)
    return [y, y]
  }
  const laneOffsetIdxById = new Map<string, number>()
  for (const [key, list] of sameLaneGroups) {
    const lane = key.split('|')[0]
    const slots: Array<Array<[number, number]>> = LANE_OFFSET_TABLE.map(() => [])
    let assigned = 0
    for (const e of [...list].sort((a, b) => a.id.localeCompare(b.id))) {
      const sY = laneY(e.source, lane)
      const tY = laneY(e.target, lane)
      if (!sY || !tY) continue
      const y0 = Math.min(sY[0], tY[0])
      const y1 = Math.max(sY[1], tY[1])
      let idx = slots.findIndex(slot => !slot.some(([a0, a1]) => a0 <= y1 && y0 <= a1))
      if (idx < 0) idx = assigned % LANE_OFFSET_TABLE.length
      assigned++
      slots[idx].push([y0, y1])
      laneOffsetIdxById.set(e.id, idx)
    }
  }

  // P1 标签避让:所有边(强语义+弱语义)预计算沿线位置,强语义优先放置(反证>直接证明>
  // 时效更新>弱语义);labelT 循环错位(0.36/0.5/0.64)退役,由避让引擎 t 值取代。
  // 弱语义标签 hover 浮现时直接用预计算位(已避开强语义标签与卡片)。
  const nodeGeom = new Map<string, { x: number; y: number; lane: LaneId }>()
  for (const n of nodes) {
    const lane = byId.get(n.id)?.type
    if (lane) nodeGeom.set(n.id, { x: n.position.x, y: n.position.y, lane: lane as LaneId })
  }
  const labelPl = labelPlacement(visibleFinal.map(e => ({
    id: e.id, source: e.source, target: e.target,
    relation: e.relation_type, weak: !STRONG_RELATIONS.has(e.relation_type),
    laneOffsetIdx: laneOffsetIdxById.get(e.id),
  })), nodeGeom)
  const edges: Edge[] = visibleFinal.map(e => {
    const rs = RELATION_STYLE[e.relation_type] ?? FALLBACK_RELATION_STYLE
    const dim = byId.get(e.source)?.collapsed || byId.get(e.target)?.collapsed
    const weak = !STRONG_RELATIONS.has(e.relation_type)
    // F3 长线压卡(拍板做法 2):泳道差 ≥2(传导 fact→conclusion、入组/依据 fact→reasoning)
    // 中缝或水平段会横穿中间列卡区——z 提到卡上,细线半透明笔直全程可见;其余边维持默认
    // (节点卡压线),短边不发生穿卡。opacity 与折叠淡化并存时取更淡的 dim。
    const sType = byId.get(e.source)?.type
    const tType = byId.get(e.target)?.type
    const sLane = sType ? LANES.indexOf(sType) : -1
    const tLane = tType ? LANES.indexOf(tType) : -1
    const longHaul = sLane >= 0 && tLane >= 0 && tLane - sLane >= 2
    const baseWidth = longHaul ? rs.strokeWidth * 0.75 : rs.strokeWidth
    return {
      id: e.id,
      source: e.source,
      target: e.target,
      type: 'chainRel' as const,
      zIndex: longHaul ? 1 : undefined,
      style: { stroke: rs.stroke, strokeWidth: baseWidth, strokeDasharray: rs.dashed ? '6 4' : rs.dotted ? '2 4' : undefined, opacity: dim ? 0.4 : longHaul ? 0.55 : undefined },
      markerEnd: { type: 'arrowclosed' as const, color: rs.stroke },
      data: {
        relation: e.relation_type,
        color: rs.stroke,
        weak,
        labelPos: labelPl.pos.get(e.id),
        labelConflict: labelPl.conflicts.includes(e.id),
        labelOn: false,
        dim: !!dim,
        laneOffsetIdx: laneOffsetIdxById.get(e.id),
        longHaul,
        detailRef: e.ruling_ids[0] ? `ruling:${e.ruling_ids[0]}` : '',
        evidenceIds: e.evidence_ids,
      },
    }
  })

  return { nodes: [...laneHeads, ...nodes], edges, byId, clippedByLane, clippedSameRoot }
}

/** 路径高亮:一级邻接;结论节点=沿边反向回溯全部上游(结论→论点→事实→来源) */
export function upstreamClosure(g: ChainGraph, startId: string): { nodes: Set<string>; edges: Set<string> } {
  const nodes = new Set<string>([startId])
  const edges = new Set<string>()
  const incoming = new Map<string, Edge[]>()
  for (const e of g.edges) {
    const list = incoming.get(e.target) ?? []
    list.push(e)
    incoming.set(e.target, list)
  }
  const walk = (id: string) => {
    for (const e of incoming.get(id) ?? []) {
      edges.add(e.id)
      if (!nodes.has(e.source)) { nodes.add(e.source); walk(e.source) }
    }
  }
  walk(startId)
  return { nodes, edges }
}

export function neighborhood(g: ChainGraph, startId: string): { nodes: Set<string>; edges: Set<string> } {
  const nodes = new Set<string>([startId])
  const edges = new Set<string>()
  for (const e of g.edges) {
    if (e.source === startId) { edges.add(e.id); nodes.add(e.target) }
    if (e.target === startId) { edges.add(e.id); nodes.add(e.source) }
  }
  return { nodes, edges }
}

/** F4 hover 邻域:端点邻接表(边 id → 与其共享 source 或 target 的边 id 集合) */
export function edgeNeighborMap(edges: Edge[]): Map<string, Set<string>> {
  const byNode = new Map<string, string[]>()
  for (const e of edges) {
    for (const p of [e.source, e.target]) {
      const list = byNode.get(p) ?? []
      list.push(e.id)
      byNode.set(p, list)
    }
  }
  const m = new Map<string, Set<string>>()
  for (const e of edges) {
    const nbrs = new Set<string>()
    for (const p of [e.source, e.target]) for (const eid of byNode.get(p) ?? []) if (eid !== e.id) nbrs.add(eid)
    m.set(e.id, nbrs)
  }
  return m
}

/** 关系词→视觉:反证暗红/时效更新琥珀虚线/同源共据点线灰/派生·前提虚线,粗细分层(方案 §五) */
export const RELATION_STYLE: Record<string, { stroke: string; strokeWidth: number; dashed?: boolean; dotted?: boolean }> = {
  '直接证明': { stroke: 'var(--s2-chain-prove)', strokeWidth: 2.4 },
  '印证': { stroke: 'var(--s2-chain-prove)', strokeWidth: 1.6 },
  '佐证': { stroke: 'var(--s2-chain-prove)', strokeWidth: 1.1 },
  '传导': { stroke: 'var(--s2-chain-infer)', strokeWidth: 1.6 },
  '前提': { stroke: 'var(--s2-chain-infer)', strokeWidth: 1.4, dashed: true },
  '同源共据': { stroke: 'var(--s2-chain-same)', strokeWidth: 1.2, dotted: true },
  '反证': { stroke: 'var(--s2-chain-against)', strokeWidth: 2.2 },
  '时效更新': { stroke: 'var(--s2-chain-temporal)', strokeWidth: 1.6, dashed: true },
  '核验': { stroke: 'var(--s2-chain-same)', strokeWidth: 1.1, dashed: true },
  '入组': { stroke: 'var(--s2-chain-same)', strokeWidth: 1.1, dashed: true },
  '依据': { stroke: 'var(--s2-chain-same)', strokeWidth: 1.1, dashed: true },
}

export const FALLBACK_RELATION_STYLE = { stroke: 'var(--s2-chain-same)', strokeWidth: 1.2 }

// ── 折线几何唯一来源(线条修正方案 20261110 §四.1;原在 ChainRelEdge,迁至共享层
//    供 labelLayout 复用——点序列与 SVG path 一次生成同源,禁止各处再拼几何)──────
export type Pt = [number, number]

/** 拐角圆角半径(px),与原 smoothstep 视觉一致 */
const CORNER_R = 8

/**
 * 折线几何唯一来源:源点 → 水平至竖折缝 → 竖折 → 水平至目标点。
 * - 常规(target.x > source.x):竖缝在两列中缝 midX(+offset);
 * - 同列折返(target.x <= source.x,前提/同源等短边):竖缝右置进源卡与邻列卡
 *   之间的列间通道(基准 = source.x + TURN_INSET,offset 来自分道表),不进任何卡片;
 * - 水平(source.y === target.y):两点直线,无拐角。
 * 返回 points = 无圆角折线几何点(标签参数化与 path 同源);path 为带圆角段
 * (二次贝塞尔 Q 近似,半径 min(CORNER_R, 相邻半段长))的 d 字符串。
 */
export function buildRelPath(
  sx: number, sy: number, _sourcePosition: Position,
  tx: number, ty: number, _targetPosition: Position,
  offset = 0,
): { path: string; points: Pt[] } {
  const xTurn = tx > sx ? (sx + tx) / 2 + offset : sx + TURN_INSET + offset
  const points: Pt[] = sy === ty
    ? [[sx, sy], [tx, ty]]
    : [[sx, sy], [xTurn, sy], [xTurn, ty], [tx, ty]]
  return { path: roundedPathD(points), points }
}

/** 折线 → SVG path d:每个内点处进入/离开段各留 r,圆角用 Q 指令近似 */
function roundedPathD(points: Pt[]): string {
  if (points.length < 2) return ''
  let d = `M ${points[0][0]} ${points[0][1]}`
  for (let i = 1; i < points.length - 1; i++) {
    const [px, py] = points[i - 1]
    const [cx, cy] = points[i]
    const [nx, ny] = points[i + 1]
    const dIn = Math.hypot(cx - px, cy - py)
    const dOut = Math.hypot(nx - cx, ny - cy)
    const r = Math.min(CORNER_R, dIn / 2, dOut / 2)
    const inX = cx - ((cx - px) / dIn) * r
    const inY = cy - ((cy - py) / dIn) * r
    const outX = cx + ((nx - cx) / dOut) * r
    const outY = cy + ((ny - cy) / dOut) * r
    d += ` L ${inX} ${inY} Q ${cx} ${cy} ${outX} ${outY}`
  }
  const last = points[points.length - 1]
  return `${d} L ${last[0]} ${last[1]}`
}

/** 沿折线按弧长取 t 点(与 path 同一 points,标签与线天然贴合) */
export function pointAt(points: Pt[], t: number): { x: number; y: number } {
  let total = 0
  const segs: number[] = []
  for (let i = 1; i < points.length; i++) {
    const d = Math.hypot(points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1])
    segs.push(d)
    total += d
  }
  let rest = Math.max(0, Math.min(1, t)) * total
  for (let i = 0; i < segs.length; i++) {
    if (rest <= segs[i] || i === segs.length - 1) {
      const r = segs[i] === 0 ? 0 : rest / segs[i]
      return { x: points[i][0] + (points[i + 1][0] - points[i][0]) * r, y: points[i][1] + (points[i + 1][1] - points[i][1]) * r }
    }
    rest -= segs[i]
  }
  const [x, y] = points[points.length - 1]
  return { x, y }
}
