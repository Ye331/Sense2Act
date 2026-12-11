import { Select } from '@base-ui/react/select'
import type { ReactNode } from 'react'

/** 统一的 Base UI Select 包装：value/onChange 受控，options 为 { value, label } 列表。 */
export function BaseSelect<T extends string>({ value, onChange, options, label }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode }[]; label?: string
}) {
  const items: Record<string, ReactNode> = {}
  for (const o of options) items[o.value] = o.label
  return <Select.Root value={value} items={items} onValueChange={v => { if (v != null) onChange(v as T) }}>
    <Select.Trigger className="select-trigger" aria-label={label}><Select.Value/><Select.Icon><span aria-hidden="true">▾</span></Select.Icon></Select.Trigger>
    <Select.Portal><Select.Positioner><Select.Popup className="select-popup">{options.map(o => <Select.Item key={o.value} value={o.value} className="select-item">{o.label}</Select.Item>)}</Select.Popup></Select.Positioner></Select.Portal>
  </Select.Root>
}
