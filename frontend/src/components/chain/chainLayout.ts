// 五泳道确定性布局:position_hint('泳道:三位序号')→ xyflow 坐标。
// 同输入同输出;折叠节点照常占位(视觉淡化),不用力导向随机布局。
import type { Edge, Node } from '@xyflow/react'
import type { ChainWebPayload, ChainWebNode, LaneId } from '../../types/chainWeb'

export const LANES: LaneId[] = ['source', 'fact', 'verification', 'reasoning', 'conclusion']

const COL_W = 300
const HEAD_H = 64
// 各泳道行距(节点卡高不一,按泳道取保守值防重叠)
const ROW_H: Record<LaneId, number> = { source: 170, fact: 150, verification: 132, reasoning: 190, conclusion: 210 }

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

  // 标签错位:同一源节点的多条出边标签沿折线循环取 0.36/0.5/0.64,避免全堆在 path 中点
  const sourceOutIdx = new Map<string, number>()
  const edges: Edge[] = visibleFinal.map(e => {
    const rs = RELATION_STYLE[e.relation_type] ?? FALLBACK_RELATION_STYLE
    const dim = byId.get(e.source)?.collapsed || byId.get(e.target)?.collapsed
    const weak = !STRONG_RELATIONS.has(e.relation_type)
    const idx = sourceOutIdx.get(e.source) ?? 0
    sourceOutIdx.set(e.source, idx + 1)
    const labelT = [0.36, 0.5, 0.64][idx % 3]
    return {
      id: e.id,
      source: e.source,
      target: e.target,
      type: 'chainRel' as const,
      style: { stroke: rs.stroke, strokeWidth: rs.strokeWidth, strokeDasharray: rs.dashed ? '6 4' : rs.dotted ? '2 4' : undefined, opacity: dim ? 0.4 : undefined },
      markerEnd: { type: 'arrowclosed' as const, color: rs.stroke },
      data: {
        relation: e.relation_type,
        color: rs.stroke,
        weak,
        labelT,
        labelOn: false,
        dim: !!dim,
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
