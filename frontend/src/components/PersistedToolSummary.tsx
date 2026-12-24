import { Check } from 'lucide-react'
import { money } from '../utils/format'

type ToolResult = Record<string, unknown>

function isRecord(value: unknown): value is ToolResult {
  return Boolean(value && typeof value === 'object' && !Array.isArray(value))
}

function resultData(data: ToolResult | null | undefined, content: string): ToolResult {
  if (data) return data
  try {
    const parsed: unknown = JSON.parse(content)
    return isRecord(parsed) ? parsed : {}
  } catch {
    return {}
  }
}

function textValue(value: unknown): string | null {
  return typeof value === 'string' || typeof value === 'number' ? String(value) : null
}

function noteValue(value: unknown): string | null {
  if (typeof value !== 'string') return null
  const note = value.replace(/\s+/g, ' ').trim()
  if (!note || note.startsWith('{') || note.startsWith('[')) return null
  return note.slice(0, 160)
}

function headline(toolName: string, result: ToolResult): string {
  if (result.status === 'duplicate_suppressed') return 'Duplicate add prevented'
  if (Array.isArray(result.items)) {
    const count = result.items.length
    const noun = toolName === 'search_restaurants'
      ? 'restaurant'
      : toolName === 'get_menu' ? 'dish' : 'cart item'
    return `${count} ${noun}${count === 1 ? '' : 's'}`
  }
  if (typeof result.total === 'number') return `${result.total} results`
  const note = noteValue(result.message)
  if (note) return note
  return 'Completed'
}

function itemLabel(item: unknown): string | null {
  if (!isRecord(item)) return null
  const name = textValue(item.name) ?? textValue(item.dish_name)
  if (!name) return null
  const quantity = textValue(item.quantity)
  const price = textValue(item.line_total) ?? textValue(item.unit_price)
  const restaurant = textValue(item.restaurant_name)
  return [
    quantity ? `${quantity} × ${name}` : name,
    restaurant,
    price ? money(price) : null,
  ].filter(Boolean).join(' · ')
}

export function PersistedToolSummary({
  toolName,
  content,
  data,
}: {
  toolName: string | null | undefined
  content: string
  data?: ToolResult | null
}) {
  const name = toolName || 'Catalogue tool'
  const result = resultData(data, content)
  const items = Array.isArray(result.items)
    ? result.items.map(itemLabel).filter((item): item is string => item !== null).slice(0, 8)
    : []
  const fieldValues: Array<[string, unknown]> = [
    ['Subtotal', result.subtotal],
    ['Delivery', result.delivery_fee],
    ['Total', result.total],
    ['Cart version', result.version],
    ['Status', result.status === 'duplicate_suppressed' ? null : result.status],
  ]
  const note = noteValue(result.message)
  if (note) fieldValues.push(['Note', note])
  const fields: Array<[string, string]> = fieldValues.flatMap(([label, value]) => {
    const text = textValue(value)
    if (!text) return []
    const formatted = ['Subtotal', 'Delivery', 'Total'].includes(label) ? money(text) : text
    return [[label, formatted]]
  })

  return (
    <details className="persisted-tool">
      <summary>
        <Check size={14} aria-hidden="true" />
        <strong>{name}</strong>
        <span>{headline(name, result)}</span>
      </summary>
      {(items.length > 0 || fields.length > 0) && (
        <div className="persisted-tool-details">
          {items.length > 0 && <ul>{items.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul>}
          {fields.map(([label, value]) => <p key={label}><strong>{label}:</strong> {value}</p>)}
        </div>
      )}
    </details>
  )
}
