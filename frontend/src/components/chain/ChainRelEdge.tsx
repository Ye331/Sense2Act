// 自定义关系边:smoothstep 直角线 + EdgeLabelRenderer 标签。
// 内置 label 固定挂 path 中点——同一节点旁多条边的中点必然堆叠(2026-11-10 目检实锤:
// 反证/直接证明/时效更新三标签屏幕距离 6-26px);本组件把标签沿折线按 labelT 参数化错位。
import { BaseEdge, EdgeLabelRenderer, getSmoothStepPath, type EdgeProps } from '@xyflow/react'

export interface ChainRelEdgeData extends Record<string, unknown> {
  relation: string
  color: string
  weak: boolean
  /** 标签在折线上的参数位置(0-1),同源出边循环错开 */
  labelT: number
  /** hover/选中时常显(弱语义边默认隐藏) */
  labelOn: boolean
  style: React.CSSProperties
}

/** smoothstep 折线点序列(源右 handle → 中缝竖折 → 目标左 handle),再按弧长取 t 点 */
function smoothPoints(sourceX: number, sourceY: number, targetX: number, targetY: number): Array<[number, number]> {
  const midX = (sourceX + targetX) / 2
  return [[sourceX, sourceY], [midX, sourceY], [midX, targetY], [targetX, targetY]]
}

function pointAt(points: Array<[number, number]>, t: number): { x: number; y: number } {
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

export function ChainRelEdge({ id, sourceX, sourceY, targetX, targetY, data, selected }: EdgeProps) {
  const d = (data ?? {}) as Partial<ChainRelEdgeData>
  const [path] = getSmoothStepPath({ sourceX, sourceY, sourcePosition: undefined, targetX, targetY, targetPosition: undefined, borderRadius: 8 })
  const p = pointAt(smoothPoints(sourceX, sourceY, targetX, targetY), d.labelT ?? 0.5)
  const showLabel = d.labelOn || selected
  return <>
    <BaseEdge id={id} path={path} style={d.style} />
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
