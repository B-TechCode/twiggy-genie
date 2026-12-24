import type { SseEvent } from '../types'

export async function* parseSseStream(
  stream: ReadableStream<Uint8Array>,
): AsyncGenerator<SseEvent> {
  const reader = stream.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let eventName = 'message'
  let dataLines: string[] = []

  const consumeLine = (line: string): SseEvent | null => {
    if (line === '') {
      if (!dataLines.length) {
        eventName = 'message'
        return null
      }
      const event = { event: eventName, data: dataLines.join('\n') }
      eventName = 'message'
      dataLines = []
      try {
        return { event: event.event, data: JSON.parse(event.data) as Record<string, unknown> }
      } catch {
        return { event: event.event, data: { raw: event.data } }
      }
    }
    if (line.startsWith(':')) return null
    const colon = line.indexOf(':')
    const field = colon < 0 ? line : line.slice(0, colon)
    const value = colon < 0 ? '' : line.slice(colon + 1).replace(/^ /, '')
    if (field === 'event') eventName = value
    if (field === 'data') dataLines.push(value)
    return null
  }

  try {
    while (true) {
      const { value, done } = await reader.read()
      buffer += decoder.decode(value, { stream: !done })
      buffer = buffer.replace(/\r\n/g, '\n').replace(/\r/g, '\n')
      let newline = buffer.indexOf('\n')
      while (newline >= 0) {
        const parsed = consumeLine(buffer.slice(0, newline))
        buffer = buffer.slice(newline + 1)
        if (parsed) yield parsed
        newline = buffer.indexOf('\n')
      }
      if (done) break
    }
    if (buffer) {
      const parsed = consumeLine(buffer)
      if (parsed) yield parsed
    }
    const finalEvent = consumeLine('')
    if (finalEvent) yield finalEvent
  } finally {
    reader.releaseLock()
  }
}

export async function sendChatMessage(
  conversationId: string,
  content: string,
  token: string,
  signal: AbortSignal,
): Promise<Response> {
  const response = await fetch(
    `${(import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000/api').replace(/\/+$/, '')}/chat/conversations/${encodeURIComponent(conversationId)}/messages`,
    {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${token}`,
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
      },
      body: JSON.stringify({ content }),
      signal,
    },
  )
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: unknown } | null
    const detail = typeof body?.detail === 'string'
      ? body.detail
      : body?.detail && typeof body.detail === 'object' && 'message' in body.detail
        ? String((body.detail as { message: unknown }).message)
        : `Chat request failed (${response.status}).`
    const error = new Error(detail) as Error & { status?: number }
    error.status = response.status
    throw error
  }
  if (!response.body) throw new Error('The server returned an empty response stream.')
  return response
}
