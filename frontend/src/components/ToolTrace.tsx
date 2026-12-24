import { Check, CircleAlert, LoaderCircle, Wrench } from 'lucide-react'
import type { ToolTrace as ToolTraceModel } from '../types'

export function ToolTrace({ trace }: { trace: ToolTraceModel }) {
  const Icon = trace.status === 'running' ? LoaderCircle : trace.status === 'failed' ? CircleAlert : Check
  return (
    <div className={`tool-trace trace-${trace.status}`}>
      <Icon size={15} className={trace.status === 'running' ? 'spin' : ''} />
      <span><Wrench size={13} /> {trace.tool}</span>
      <small>{trace.summary ?? (trace.status === 'running' ? 'Working…' : '')}</small>
      {trace.latencyMs !== undefined && <small>{Math.round(trace.latencyMs)} ms</small>}
    </div>
  )
}
