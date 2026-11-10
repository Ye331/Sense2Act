// 五泳道确定性布局:position_hint('泳道:三位序号')→ xyflow 坐标。
// 同输入同输出;折叠节点照常占位(视觉淡化),不用力导向随机布局。
import type { Edge, Node, Position } from '@xyflow/react'
import type { ChainWebPayload, ChainWebNode, ChainWebEdge, LaneId } from '../../types/chainWeb'
import { labelPlacement } from './labelLayout'

export const LANES: LaneId[] = ['source', 'fact', 'verification', 'reasoning', 'conclusion']

const HEAD_H = 64
// 各泳道行距(节点卡高不一,按泳道取保守值防重叠)
const ROW_H: Record<LaneId, number> = { source: 170, fact: 150, verification: 132, reasoning: 190, conclusion: 210 }

// ── P2b 动态车道与列间距(施工单 20261110 §三.P2b)────────────
// 卡宽(chain.css .chain-card width=256)与节点左缘相对列起点偏移(单一来源)
export const CARD_W = 256
const NODE_PAD_X = 22
const CARD_RIGHT = NODE_PAD_X + CARD_W   // 278 = 卡右缘相对列起点
const MIN_GAP = 300                      // 最小列间距(现状 300 → 最小中缝 44)
const LANE_STEP = 12                     // 车道间距(相邻车道竖缝 x 距)
const LANE_PAD = 6                       // 通道起点到首车道偏移;n 车道占用宽 = 12n+12
// 各泳道卡高估算(实测 avg/max 之间,偏保守覆盖真实卡高;锚点 y 与标签碰撞矩形同值)
export const CARD_H: Record<LaneId, number> = { source: 96, fact: 80, verification: 80, reasoning: 82, conclusion: 52 }

// ── P2a 节点端口分配(施工单 20261110 §三.P2a;拍板=溢出扇出)────────────
// 同节点出/入边按(对端行位 y, edgeId)确定性排序分端口。间距 = max(PORT_MIN_GAP,
// 卡高估算/(n+1)):低度数在卡内自然展开,高度数(实测忻州 E2 出度 15 / h2 入度 9,
// 卡内均分仅 6~7px)均匀扇出、溢出到行距空白(Handle 不可见,行距 132~210px 充足)。
// 下限取 13px 留 DOM 实测浮点余量,保「相邻锚点 ≥12px」恒真。
export const PORT_MIN_GAP = 13

/** 端口 Handle top 表(px,相对卡顶,基准=估算卡高中点):n=1 → [CARD_H/2]。
 *  锚点故意用估算中点而非真实中点:真实卡高内容决定、JS 不可知,若锚真实中点,
 *  真实折线与避让引擎的估算折线差 ≤11px(忻州 source est 96/实 118),标签避让
 *  判定会「估算 clear/实撞」;锚估算中点后渲染几何 ≡ 布局模型几何,判定精确。 */
function portTops(n: number, lane: LaneId): number[] {
  const gap = Math.max(PORT_MIN_GAP, CARD_H[lane] / (n + 1))
  return Array.from({ length: n }, (_, i) => CARD_H[lane] / 2 + (i - (n - 1) / 2) * gap)
}

/** 节点三组端口 Handle top(px,相对卡顶,ChainCard 据此渲染多 Handle) */
export interface NodePorts { out: number[]; in: number[]; rin: number[] }

/** 自定义节点携带的数据(xyflow 要求 Record<string, unknown>) */
export interface ChainNodeData extends Record<string, unknown> {
  chain: ChainWebNode
  /** P2a 端口偏移(泳道头等无 Handle 节点不携带) */
  ports?: NodePorts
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

  // 节点占位(坐标在分道 + 列前缀和之后统一回填)
  const nodes: Node<ChainNodeData>[] = visible.map(n => ({
    id: n.id,
    type: n.type,
    position: { x: 0, y: 0 }, // 占位,下方统一回填
    data: { chain: n },
    draggable: false,
  }))
  const nodeById = new Map(nodes.map(n => [n.id, n]))

  // 裁边计数(显式注记,不静默——方案 §五 "永远显示省略数量"):
  // 先按同源开关裁,再按两端可见裁;两段各记各的数
  let clippedSameRoot = 0
  const afterSameRoot = opts.showSameRoot ? payload.edges : payload.edges.filter(e => {
    if (e.relation_type === '同源共据') { clippedSameRoot++; return false }
    return true
  })
  const visibleFinal = afterSameRoot.filter(e => visibleIds.has(e.source) && visibleIds.has(e.target))
  const clippedByLane = afterSameRoot.length - visibleFinal.length

  // P2a 端口分配(施工单 20261110 §三.P2a;拍板=溢出扇出):在可见边集合上统计度数
  // (筛选裁边后度数随视图变化,端口重排仍确定性)。同列入边(sLane===tLane:前提折返/
  // 同源共据)走目标卡右侧 Handle(rin 组)——回程水平腿从中缝直接进卡右缘,不再横穿卡体
  // (P0 诊断 ③ 非长线穿卡 2/6/5 的根治);其余入边走左侧。组内排序键 (对端锚点 y,
  // edgeId) 全确定;xyflow 按 Handle 实位算锚点,不用虚拟端口。
  // 位置:先于 P2b 车道分配——车道 y 区间须用端口锚点(见下)。
  const rowTopY = (nodeId: string): number | null => {
    const lane = byId.get(nodeId)?.type
    const pos = nodePos.get(nodeId)
    if (!lane || pos === undefined) return null
    return HEAD_H + 28 + pos * ROW_H[lane as LaneId]
  }
  // 锚点 y = 卡中点(行顶 + 卡高/2);用左上角会让跨列边(卡高不同)同行的 y 区间退化单点
  const nodeAnchorY = (nodeId: string): number | null => {
    const lane = byId.get(nodeId)?.type
    return lane ? (rowTopY(nodeId) ?? 0) + CARD_H[lane as LaneId] / 2 : null
  }
  const outBy = new Map<string, ChainWebEdge[]>()
  const inBy = new Map<string, ChainWebEdge[]>()
  const foldBy = new Map<string, ChainWebEdge[]>()
  for (const e of visibleFinal) {
    const out = outBy.get(e.source) ?? []
    out.push(e); outBy.set(e.source, out)
    const sType = byId.get(e.source)?.type
    const tType = byId.get(e.target)?.type
    const group = sType && sType === tType ? foldBy : inBy
    const ins = group.get(e.target) ?? []
    ins.push(e); group.set(e.target, ins)
  }
  const srcHandle = new Map<string, string>()
  const tgtHandle = new Map<string, string>()
  const srcOff = new Map<string, number>()
  const tgtOff = new Map<string, { off: number; side: 'left' | 'right' }>()
  const nodePorts = new Map<string, NodePorts>()
  for (const n of nodes) {
    const lane = byId.get(n.id)?.type as LaneId | undefined
    if (!lane) continue
    const byPeer = (a: ChainWebEdge, b: ChainWebEdge, aPeer: string, bPeer: string): number =>
      (nodeAnchorY(aPeer) ?? 0) - (nodeAnchorY(bPeer) ?? 0) || a.id.localeCompare(b.id)
    const outs = [...(outBy.get(n.id) ?? [])].sort((a, b) => byPeer(a, b, a.target, b.target))
    const ins = [...(inBy.get(n.id) ?? [])].sort((a, b) => byPeer(a, b, a.source, b.source))
    const rins = [...(foldBy.get(n.id) ?? [])].sort((a, b) => byPeer(a, b, a.source, b.source))
    const outOff = portTops(outs.length, lane)
    const inOff = portTops(ins.length, lane)
    const rinOff = portTops(rins.length, lane)
    nodePorts.set(n.id, { out: outOff, in: inOff, rin: rinOff })
    outs.forEach((e, i) => { srcHandle.set(e.id, `out:${i}`); srcOff.set(e.id, outOff[i]) })
    ins.forEach((e, i) => { tgtHandle.set(e.id, `in:${i}`); tgtOff.set(e.id, { off: inOff[i], side: 'left' }) })
    rins.forEach((e, i) => { tgtHandle.set(e.id, `rin:${i}`); tgtOff.set(e.id, { off: rinOff[i], side: 'right' }) })
  }
  // 节点回填端口(泳道头等无 Handle 节点不带 ports,ChainCard 回落单锚点)
  for (const n of nodes) {
    const ports = nodePorts.get(n.id)
    if (ports) n.data = { ...n.data, ports }
  }

  // P2b 动态车道(施工单 §三.P2b):竖缝 x 基准相同的边同组——span≤1(同列折返/相邻跨列)
  // 竖缝落中缝 sLane,共用车道并驱动列间距;span≥2 长线竖缝在中点,按 (sLane,tLane) 分组
  // 治多对一共线(穿卡仍保留拍板形态,不驱动列间距)。组内扫描线贪心车道不封顶。
  // y 区间锚点=行顶+端口 Handle top(P2a 后含卡高中点基准):扇出后真实竖缝从端口 y 起,
  // 仍用卡中点会让同一节点扇出的边群 y 区间同锚退化,扫描线 end<=y0 复用同一车道 →
  // 竖缝共线(实测 E2 fan 撞车)。
  const laneGroups = new Map<string, Array<{ id: string; y0: number; y1: number }>>()
  for (const e of visibleFinal) {
    const sType = byId.get(e.source)?.type
    const tType = byId.get(e.target)?.type
    const sLane = sType ? LANES.indexOf(sType) : -1
    const tLane = tType ? LANES.indexOf(tType) : -1
    if (sLane < 0 || tLane < sLane) continue
    const sY = rowTopY(e.source)
    const tY = rowTopY(e.target)
    if (sY == null || tY == null) continue
    const key = (tLane - sLane <= 1 ? `seam:${sLane}` : `long:${sLane}:${tLane}`)
    const list = laneGroups.get(key) ?? []
    const sy = sY + (srcOff.get(e.id) ?? 0)
    const ty = tY + (tgtOff.get(e.id)?.off ?? 0)
    list.push({ id: e.id, y0: Math.min(sy, ty), y1: Math.max(sy, ty) })
    laneGroups.set(key, list)
  }
  const laneIdxById = new Map<string, number>()
  const laneCounts: number[] = LANES.map(() => 0)
  for (const [key, rawList] of laneGroups) {
    // 按 y0 升序(id 兜底)确定性排序,扫描线贪心车道最优
    const list = [...rawList].sort((a, b) => a.y0 - b.y0 || a.id.localeCompare(b.id))
    const ends: number[] = []
    for (const e of list) {
      let lane = ends.findIndex(end => end <= e.y0)
      if (lane < 0) { lane = ends.length; ends.push(0) }
      ends[lane] = Math.max(ends[lane], e.y1)   // 必须 max 更新(直赋会让短边缩短占用记录致误复用)
      laneIdxById.set(e.id, lane)
    }
    if (key.startsWith('seam:')) laneCounts[Number(key.slice(5))] = ends.length
  }

  // P2b 列间距容量驱动:列 x 改前缀和,列间距 = max(300, 卡宽 + 通道容量),
  // 通道容量 = 12×车道数 + 12(车道需求来自 source 列右缘通道,即中缝 k)。
  const colX: number[] = [0]
  for (let k = 0; k < LANES.length - 1; k++) {
    const capacity = LANE_STEP * laneCounts[k] + LANE_PAD * 2
    colX.push(colX[k] + Math.max(MIN_GAP, CARD_W + capacity))
  }

  // 回填节点坐标 + 泳道头(列 x 前缀和确定后)
  for (const lane of LANES) {
    const col = LANES.indexOf(lane)
    laneOrder[lane].forEach((id, i) => {
      const n = nodeById.get(id)
      if (n) n.position = { x: colX[col] + NODE_PAD_X, y: HEAD_H + 28 + i * ROW_H[lane] }
    })
  }
  const laneHeads: Node<ChainNodeData>[] = payload.layers
    .filter(l => !opts.hiddenLanes.has(l.id))
    .map(l => ({
      id: `head:${l.id}`,
      type: 'laneHeader' as const,
      position: { x: colX[LANES.indexOf(l.id)] + NODE_PAD_X, y: 0 },
      data: { chain: { id: `head:${l.id}`, type: l.id, label: l.label, status: '', position_hint: '', collapsed: false, provenance_ids: [], detail_ref: '', num: '', lineage_root: '', sub_type: '' }, description: l.description },
      draggable: false,
      selectable: false,
      deletable: false,
    }))

  // 每条边竖缝绝对 x:span≤1 = 中缝起点(卡右缘)+6+车道×12;长线 = 中点 + 车道×12
  // (治多对一共线,竖缝仍穿中间列卡区,保留拍板压卡形态)
  const xTurnById = new Map<string, number>()
  for (const e of visibleFinal) {
    const sType = byId.get(e.source)?.type
    const tType = byId.get(e.target)?.type
    const sLane = sType ? LANES.indexOf(sType) : -1
    const tLane = tType ? LANES.indexOf(tType) : -1
    if (sLane < 0 || tLane < sLane) continue
    const lane = laneIdxById.get(e.id) ?? 0
    if (tLane - sLane >= 2) {
      const sNode = nodeById.get(e.source)
      const tNode = nodeById.get(e.target)
      if (sNode && tNode) xTurnById.set(e.id, (sNode.position.x + CARD_W + tNode.position.x) / 2 + lane * LANE_STEP)
    } else {
      xTurnById.set(e.id, colX[sLane] + CARD_RIGHT + LANE_PAD + lane * LANE_STEP)
    }
  }

  // P1 标签避让:所有边(强语义+弱语义)预计算沿线位置,强语义优先放置(反证>直接证明>
  // 时效更新>弱语义);labelT 循环错位(0.36/0.5/0.64)退役,由避让引擎 t 值取代。
  // 弱语义标签 hover 浮现时直接用预计算位(已避开强语义标签与卡片)。
  // P2a:避让几何消费端口锚点(sOff/tOff/tSide),与真实折线同源。
  const nodeGeom = new Map<string, { x: number; y: number; lane: LaneId }>()
  for (const n of nodes) {
    const lane = byId.get(n.id)?.type
    if (lane) nodeGeom.set(n.id, { x: n.position.x, y: n.position.y, lane: lane as LaneId })
  }
  const labelPl = labelPlacement(visibleFinal.map(e => ({
    id: e.id, source: e.source, target: e.target,
    relation: e.relation_type, weak: !STRONG_RELATIONS.has(e.relation_type),
    xTurn: xTurnById.get(e.id),
    sOff: srcOff.get(e.id) ?? 0,
    tOff: tgtOff.get(e.id)?.off ?? 0,
    tSide: tgtOff.get(e.id)?.side ?? 'left',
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
      // P2a 端口:xyflow 按 Handle 实位(id 对应)算锚点;同列边目标走右侧 rin Handle
      sourceHandle: srcHandle.get(e.id),
      targetHandle: tgtHandle.get(e.id),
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
        xTurn: xTurnById.get(e.id),
        laneIdx: laneIdxById.get(e.id),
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
 * 折线几何唯一来源:源点 → 水平至竖缝 → 竖折 → 水平至目标点。
 * 竖缝绝对 x 由调用方传入(xTurn,chainLayout 构图时按车道定位或长线中点算好),
 * 本函数只拼折线不裁决车道(点序列唯一来源不变,标签参数化与 path 同源)。
 * - 缺省回落(防御,正常路径不触发):跨列 (sx+tx)/2,折返 sx+22(旧中缝半宽);
 * - 水平(source.y === target.y):两点直线,无拐角。
 * 返回 points = 无圆角折线几何点;path 为带圆角段
 * (二次贝塞尔 Q 近似,半径 min(CORNER_R, 相邻半段长))的 d 字符串。
 */
export function buildRelPath(
  sx: number, sy: number, _sourcePosition: Position,
  tx: number, ty: number, _targetPosition: Position,
  xTurn?: number,
): { path: string; points: Pt[] } {
  const turn = xTurn ?? (tx > sx ? (sx + tx) / 2 : sx + (MIN_GAP - CARD_W) / 2)
  const points: Pt[] = sy === ty
    ? [[sx, sy], [tx, ty]]
    : [[sx, sy], [turn, sy], [turn, ty], [tx, ty]]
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
