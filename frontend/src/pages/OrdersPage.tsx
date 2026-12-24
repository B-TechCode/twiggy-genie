import { useCallback, useEffect, useState } from 'react'
import { Check, Clock3, LoaderCircle, RefreshCw, XCircle } from 'lucide-react'
import { errorMessage } from '../api/client'
import { OrderSummary } from '../components/OrderSummary'
import { useAuth } from '../contexts/useAuth'
import type { Order, OrderStatus } from '../types'
import { money, statusLabel } from '../utils/format'

const lifecycle: OrderStatus[] = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']

export function OrdersPage() {
  const { request } = useAuth()
  const [orders, setOrders] = useState<Order[]>([])
  const [selected, setSelected] = useState<Order | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)

  const applyOrderList = useCallback((items: Order[]) => {
    setOrders(items)
    setSelected((current) => current ? items.find((item) => item.id === current.id) ?? current : items[0] ?? null)
    setError('')
  }, [])

const loadOrders = useCallback(async () => {
  try {
    const result = await request<{ items: Order[] }>('/orders')
    applyOrderList(result.items)
  } catch (cause) {
    setError(errorMessage(cause))
  } finally {
    setLoading(false)
  }
}, [applyOrderList, request])

  useEffect(() => {
    let active = true
    request<{ items: Order[] }>('/orders').then((result) => {
      if (active) applyOrderList(result.items)
    }).catch((cause) => {
      if (active) setError(errorMessage(cause))
    }).finally(() => {
      if (active) setLoading(false)
    })
    return () => { active = false }
  }, [applyOrderList, request])
  useEffect(() => {
    const timer = window.setInterval(() => { void loadOrders() }, 30_000)
    return () => window.clearInterval(timer)
  }, [loadOrders])

  const refreshSelected = async () => {
    if (!selected) return
    setBusy(true)
    try {
      const refreshed = await request<Order>(`/orders/${selected.id}/track`)
      setSelected(refreshed)
      setOrders((current) => current.map((item) => item.id === refreshed.id ? refreshed : item))
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setBusy(false)
    }
  }

  const cancel = async () => {
    if (!selected || !['PLACED', 'ACCEPTED'].includes(selected.status) || busy) return
    setBusy(true)
    setError('')
    try {
      const updated = await request<Order>(`/orders/${selected.id}/cancel`, { method: 'POST' })
      setSelected(updated)
      setOrders((current) => current.map((item) => item.id === updated.id ? updated : item))
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setBusy(false)
    }
  }

  const currentIndex = selected ? lifecycle.indexOf(selected.status) : -1

  return (
    <section className="content-page orders-page">
      <div className="page-heading orders-heading"><div><span className="eyebrow">From your table to your door</span><h1>Order history</h1><p>Track the latest updates for your orders.</p></div><button className="button-secondary" onClick={() => { setLoading(true); void loadOrders() }}><RefreshCw size={15} /> Refresh</button></div>
      {error && <p className="inline-error" role="alert">{error}</p>}
      {loading ? <div className="page-loading"><LoaderCircle className="spin" /> Loading orders…</div> : orders.length === 0 ? (
        <div className="orders-empty"><Clock3 size={30} /><h2>No orders yet</h2><p>When you confirm an order, it will appear here.</p></div>
      ) : (
        <div className="orders-layout">
          <div className="order-list">
            {orders.map((order) => (
              <button className={`order-list-item ${selected?.id === order.id ? 'selected' : ''}`} key={order.id} onClick={() => setSelected(order)}>
                <span className="order-list-top"><strong>Order #{order.id}</strong><span className={`status-badge status-${order.status.toLowerCase()}`}>{statusLabel(order.status)}</span></span>
                <small>{order.items.map((item) => item.dish_name).slice(0, 2).join(', ')}</small>
                <span>{money(order.total)}</span>
              </button>
            ))}
          </div>
          {selected && (
            <article className="order-detail">
              <div className="order-detail-heading"><div><span className="eyebrow">Order #{selected.id}</span><h2>{statusLabel(selected.status)}</h2></div><button className="icon-button" aria-label="Refresh order tracking" onClick={() => void refreshSelected()} disabled={busy}><RefreshCw size={17} /></button></div>
              {selected.status === 'CANCELLED' ? <p className="cancelled-state"><XCircle size={18} /> This order was cancelled.</p> : (
                <div className="timeline">
                  {lifecycle.map((status, index) => (
                    <div className={`timeline-step ${index <= currentIndex ? 'complete' : ''} ${index === currentIndex ? 'current' : ''}`} key={status}>
                      <span className="timeline-dot">{index < currentIndex ? <Check size={12} /> : index + 1}</span>
                      <span>{statusLabel(status)}</span>
                    </div>
                  ))}
                </div>
              )}
              <div className="order-items">
                {selected.items.map((item) => <div className="order-item" key={`${item.dish_id}-${item.dish_name}`}><span>{item.quantity} × {item.dish_name}<small>{item.restaurant_name ?? item.restaurant_id ?? ''}</small></span><strong>{money(item.line_total)}</strong></div>)}
              </div>
              <OrderSummary order={selected} />
              {['PLACED', 'ACCEPTED'].includes(selected.status) && <button className="button-secondary cancel-order" onClick={() => void cancel()} disabled={busy}><XCircle size={16} /> Cancel order</button>}
            </article>
          )}
        </div>
      )}
    </section>
  )
}
