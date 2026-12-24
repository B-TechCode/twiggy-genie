import { describe, expect, it, vi } from 'vitest'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { apiRequest, ApiError, errorMessage } from './api/client'
import { parseSseStream } from './api/sse'
import type { Cart } from './types'
import { canSubmitApproval, claimSingleFlight, replaceCart, applyToolEvent } from './utils/state'
import { money } from './utils/format'
import { AssistantMarkdown } from './components/AssistantMarkdown'
import { PersistedToolSummary } from './components/PersistedToolSummary'
import { OrderSummary } from './components/OrderSummary'
import type { Order } from './types'

describe('frontend foundations', () => {
  it('parses fragmented UTF-8 SSE events and multiline data fields', async () => {
    const encoder = new TextEncoder()
    const bytes = encoder.encode('event: message_delta\r\ndata: {"delta":"café 🍛"}\r\ndata: continued\r\n\r\nevent: done\ndata: {"status":"completed"}\n\n')
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(bytes.slice(0, 42))
        controller.enqueue(bytes.slice(42, 49))
        controller.enqueue(bytes.slice(49))
        controller.close()
      },
    })
    const received = []
    for await (const event of parseSseStream(stream)) received.push(event)
    expect(received).toEqual([
      { event: 'message_delta', data: { raw: '{"delta":"café 🍛"}\ncontinued' } },
      { event: 'done', data: { status: 'completed' } },
    ])
  })

  it('formats INR values represented as decimals or numbers', () => {
    expect(money('343.50')).toContain('343.50')
    expect(money(343)).toContain('343')
  })

  it('converts authenticated HTTP failures into useful auth errors', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(
      JSON.stringify({ detail: 'Incorrect email or password.' }),
      { status: 401, headers: { 'Content-Type': 'application/json' } },
    ))
    vi.stubGlobal('fetch', fetchMock)
    try {
      await expect(apiRequest('/auth/me', 'test-token')).rejects.toMatchObject({
        status: 401,
        message: 'Incorrect email or password.',
      })
      expect(errorMessage(new ApiError('Expired', 401))).toBe('Your session expired. Please sign in again.')
      const requestHeaders = new Headers(fetchMock.mock.calls[0]?.[1]?.headers)
      expect(requestHeaders.get('Authorization')).toBe('Bearer test-token')
    } finally {
      vi.unstubAllGlobals()
    }
  })

  it('updates a started tool trace with completion state and measured duration', () => {
    const started = applyToolEvent([], 'started', { tool: 'search_restaurants', call_id: 'call-1' })
    const complete = applyToolEvent(started, 'completed', {
      tool: 'search_restaurants',
      call_id: 'call-1',
      result: { total: 18 },
      latency_ms: 42,
    })
    expect(complete).toMatchObject([
      { key: 'call-1', status: 'completed', latencyMs: 42, summary: '18 results' },
    ])
    const startedWithoutId = applyToolEvent([], 'started', { tool: 'get_menu' })
    expect(applyToolEvent(startedWithoutId, 'failed', {
      tool: 'get_menu',
      error: { message: 'Not found' },
    })[0].status).toBe('failed')
  })

  it('accepts the newest cart version and prevents approval while busy or expired', () => {
    const oldCart = { version: 3, total: '100' } as Cart
    const freshCart = { version: 4, total: '200' } as Cart
    expect(replaceCart(freshCart, oldCart)).toBe(freshCart)
    expect(replaceCart(oldCart, freshCart)).toBe(freshCart)
    expect(canSubmitApproval(true)).toBe(false)
    expect(canSubmitApproval(false, new Date(Date.now() - 1000).toISOString())).toBe(false)
    expect(canSubmitApproval(false, new Date(Date.now() + 60_000).toISOString())).toBe(true)
    const actionLock = { current: false }
    expect(claimSingleFlight(actionLock, false)).toBe(true)
    expect(claimSingleFlight(actionLock, false)).toBe(false)
    actionLock.current = false
    expect(claimSingleFlight(actionLock, false)).toBe(true)
  })

  it('renders safe assistant Markdown with bold, lists and line breaks', () => {
    const markup = renderToStaticMarkup(createElement(AssistantMarkdown, {
      content: '**Bold choice**\n\n- First dish\n- Second dish\n\nLine one\nLine two\n\n<script>alert(1)</script>',
    }))
    expect(markup).toContain('<strong>Bold choice</strong>')
    expect(markup).toContain('<ul>')
    expect(markup).toContain('<li>First dish</li>')
    expect(markup).toContain('<br/>')
    expect(markup).not.toContain('<script')
    expect(markup).not.toContain('onerror=')
  })

  it('shows a compact collapsible tool summary instead of persisted JSON', () => {
    const content = JSON.stringify({ items: [{ name: 'Mysore Dosa', quantity: 1 }], secret: 'hidden' })
    const markup = renderToStaticMarkup(createElement(PersistedToolSummary, {
      toolName: 'get_menu',
      content,
      data: {
        items: [{ name: 'Mysore Dosa', quantity: 1, restaurant_name: 'R1' }],
        secret: 'hidden',
        message: '{"token":"hidden"}',
      },
    }))
    expect(markup).toContain('<details')
    expect(markup).toContain('get_menu')
    expect(markup).toContain('1 dish')
    expect(markup).toContain('Mysore Dosa')
    expect(markup).not.toContain(content)
    expect(markup).not.toContain('secret')
    expect(markup).not.toContain('hidden</li>')
  })

  it('hides delivery estimates for cancelled orders and labels simulated totals accurately', () => {
    const order: Order = {
      id: 1,
      status: 'CANCELLED',
      subtotal: '343.00',
      delivery_fee: '0.00',
      total: '343.00',
      delivery_address: 'Bengaluru',
      expected_delivery_at: '2026-12-24T13:00:00Z',
      status_updated_at: null,
      items: [],
    }
    const markup = renderToStaticMarkup(createElement(OrderSummary, { order }))
    expect(markup).toContain('Bengaluru')
    expect(markup).not.toContain('Estimated delivery')
    expect(markup).toContain('Order total')
    expect(markup).not.toContain('Total paid')
  })
})
