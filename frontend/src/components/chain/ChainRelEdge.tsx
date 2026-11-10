// 自定义关系边:直角折线 + EdgeLabelRenderer 标签。
// 唯一几何源 = buildRelPath(线条渲染修正方案 §四.1,迁至 chainLayout):折线点序列与
// SVG path d 一次生成同源,标签位置取同一点序列按弧长参数化——禁止组件内再各自拼
// 几何、禁止与 getSmoothStepPath 混用。此前 getSmoothStepPath 传 undefined position,
// xyflow 回落 Bottom/Top 垂直走线(实测 40/40 起笔垂直),标签另用 smoothPoints 自拼
// 几何,path 与标签位置隐性错位——本次一并根治。
import { BaseEdge, EdgeLabelRenderer, type EdgeProps } from '@xyflow/react'
import { buildRelPath, pointAt, LANE_OFFSET_TABLE } from './chainLayout'

export interface ChainRelEdgeData extends Record<string, unknown> {
  relation: string
  color: string
  weak: boolean
  /** hover/选中时常显(弱语义边默认隐藏) */
  labelOn: boolean
  /** F2 同列分道序号(0=跨列边不分道),映射 LANE_OFFSET_TABLE 得竖缝偏移 px */
  laneOffsetIdx?: number
  /** P1 标签避让位:沿线弧长参数 t + 垂直偏移 dy(贴线仍由 pointAt 保证) */
  labelPos?: { t: number; dy: number }
  /** P1 避让失败(所有候选均碰撞),统计条显式注记用 */
  labelConflict?: boolean
}

export function ChainRelEdge({ id, sourceX, sourceY, sourcePosition, targetX, targetY, targetPosition, style, markerEnd, data, selected }: EdgeProps) {
  const d = (data ?? {}) as Partial<ChainRelEdgeData>
  // position 一律透传 EdgeProps 实参(节点 Handle=Right/Left,xyflow 已按此算锚点;
  // 写死或 undefined 会回落 Bottom/Top 垂直走线=本次事故根因,契约 §四.2)
  const { path, points } = buildRelPath(sourceX, sourceY, sourcePosition, targetX, targetY, targetPosition, d.laneOffsetIdx !== undefined ? LANE_OFFSET_TABLE[d.laneOffsetIdx % LANE_OFFSET_TABLE.length] : 0)
  // P1 避让位:基点仍沿线(pointAt 用真实 points 贴线),dy 只做垂直微偏(<8px 保断言④)
  const lp = d.labelPos ?? { t: 0.5, dy: 0 }
  const base = pointAt(points, lp.t)
  const p = { x: base.x, y: base.y + lp.dy }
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
