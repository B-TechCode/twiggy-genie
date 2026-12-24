import type { Cart, ToolTrace } from '../types'

export function summarizeToolResult(result: Record<string, unknown>): string {
  const total = result.total
  if (typeof total === 'number') return `${total} results`
  if (Array.isArray(result.items)) return `${result.items.length} item${result.items.length === 1 ? '' : 's'}`
  if (typeof result.message === 'string') return result.message
  return 'Completed successfully'
}

export function applyToolEvent(
  traces: ToolTrace[],
  event: 'started' | 'completed' | 'failed',
  data: Record<string, unknown>,
): ToolTrace[] {
  const tool = typeof data.tool === 'string' ? data.tool : 'Tool'
  const callId = typeof data.call_id === 'string' ? data.call_id : undefined
  const key = callId ?? `${tool}:${traces.length}`
  if (event === 'started') {
    return [...traces, { key, tool, status: 'running', startedAt: Date.now() }]
  }
  let index = callId ? traces.findIndex((trace) => trace.key === key) : -1
  if (!callId) {
    for (let candidate = traces.length - 1; candidate >= 0; candidate -= 1) {
      if (traces[candidate].tool === tool && traces[candidate].status === 'running') {
        index = candidate
        break
      }
    }
  }
  if (index < 0) return traces
  const updated = [...traces]
  const trace = updated[index]
  const result = (event === 'completed' ? data.result : data.error) as Record<string, unknown> | undefined
  const latencyMs = typeof data.latency_ms === 'number'
    ? data.latency_ms
    : Date.now() - trace.startedAt
  updated[index] = {
    ...trace,
    status: event,
    latencyMs,
    summary: event === 'completed'
      ? summarizeToolResult(result ?? {})
      : typeof result?.message === 'string' ? result.message : 'The operation could not be completed.',
  }
  return updated
}

export function replaceCart(current: Cart | null, next: Cart): Cart {
  if (current && next.version < current.version) return current
  return next
}

export function approvalIsExpired(expiresAt?: string): boolean {
  return Boolean(expiresAt && new Date(expiresAt).getTime() <= Date.now())
}

export function canSubmitApproval(busy: boolean, expiresAt?: string): boolean {
  return !busy && !approvalIsExpired(expiresAt)
}

export function claimSingleFlight(lock: { current: boolean }, busy: boolean): boolean {
  if (busy || lock.current) return false
  lock.current = true
  return true
}
