// 自定义关系边:直角折线 + EdgeLabelRenderer 标签。
// 唯一几何源 = buildRelPath(线条渲染修正方案 §四.1):折线点序列与 SVG path d 一次生成
// 同源,标签位置取同一点序列按弧长参数化——禁止组件内再各自拼几何、禁止与
// getSmoothStepPath 混用。此前 getSmoothStepPath 传 undefined position,xyflow 回落
// Bottom/Top 垂直走线(实测 40/40 起笔垂直),标签另用 smoothPoints 自拼几何,
// path 与标签位置隐性错位——本次一并根治。
import { BaseEdge, EdgeLabelRenderer, type EdgeProps, type Position } from '@xyflow/react'
import { LANE_OFFSET_TABLE, TURN_INSET } from './chainLayout'

export interface ChainRelEdgeData extends Record<string, unknown> {
  relation: string
  color: string
  weak: boolean
  /** 标签在折线上的参数位置(0-1),同源出边循环错开 */
  labelT: number
  /** hover/选中时常显(弱语义边默认隐藏) */
  labelOn: boolean
  /** F2 同列分道序号(0=跨列边不分道),映射 LANE_OFFSET_TABLE 得竖缝偏移 px */
  laneOffsetIdx?: number
}

type Pt = [number, number]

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
function pointAt(points: Pt[], t: number): { x: number; y: number } {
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

export function ChainRelEdge({ id, sourceX, sourceY, sourcePosition, targetX, targetY, targetPosition, style, markerEnd, data, selected }: EdgeProps) {
  const d = (data ?? {}) as Partial<ChainRelEdgeData>
  // position 一律透传 EdgeProps 实参(节点 Handle=Right/Left,xyflow 已按此算锚点;
  // 写死或 undefined 会回落 Bottom/Top 垂直走线=本次事故根因,契约 §四.2)
  const { path, points } = buildRelPath(sourceX, sourceY, sourcePosition, targetX, targetY, targetPosition, d.laneOffsetIdx !== undefined ? LANE_OFFSET_TABLE[d.laneOffsetIdx % LANE_OFFSET_TABLE.length] : 0)
  const p = pointAt(points, d.labelT ?? 0.5)
  const showLabel = d.labelOn || selected
  return <>
    {/* style/markerEnd 在 Edge 顶层(xyflow 契约),不在 data——曾误读 data.style 导致
        线色/粗细/虚实/箭头/淡化全程未渲染(全灰默认线,2026-11-10 探针实锤后修复) */}
    <BaseEdge id={id} path={path} style={style} markerEnd={markerEnd} />
    <EdgeLabelRenderer>
      {showLabel && (
        <div
          className={'chain-rel-label' + (d.weak ? ' chain-rel-label-weak' : '')}
          style={{
            transform: `translate(-50%, -50%) translate(${p.x}px, ${p.y}px)`,
            color: d.color,
            borderColor: d.color,
          }}
        >
          {d.relation}
        </div>
      )}
    </EdgeLabelRenderer>
  </>
}
