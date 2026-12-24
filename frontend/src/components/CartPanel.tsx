import { Minus, Plus, ShoppingBag, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, errorMessage } from '../api/client'
import { useAuth } from '../contexts/useAuth'
import type { Cart, Profile } from '../types'
import { money } from '../utils/format'
import { replaceCart } from '../utils/state'

interface CartPanelProps {
  profile: Profile | null
  refreshKey: number
  onMutation: () => void
}

export function CartPanel({ profile, refreshKey, onMutation }: CartPanelProps) {
  const { request } = useAuth()
  const [cart, setCart] = useState<Cart | null>(null)
  const [loading, setLoading] = useState(true)
  const [busyDish, setBusyDish] = useState<string | null>(null)
  const [error, setError] = useState('')
  const restaurantNames = useRef(new Map<string, string>())

  const refresh = useCallback(async () => {
    try {
      const next = await request<Cart>('/cart')
      const ids = [...new Set(next.items.map((item) => item.restaurant_id))]
      const lookups = await Promise.all(ids.map(async (id) => {
        if (restaurantNames.current.has(id)) return true
        try {
          const restaurant = await request<{ name: string }>(`/restaurants/${encodeURIComponent(id)}`)
          restaurantNames.current.set(id, restaurant.name)
          return true
        } catch {
          restaurantNames.current.set(id, `Restaurant ${id}`)
          return false
        }
      }))
      const enriched = {
        ...next,
        items: next.items.map((item) => ({
          ...item,
          restaurant_name: restaurantNames.current.get(item.restaurant_id) ?? `Restaurant ${item.restaurant_id}`,
        })),
      }
      setCart((current) => replaceCart(current, enriched))
      setError(lookups.every(Boolean) ? '' : 'Some restaurant names could not be loaded; catalogue IDs are shown instead.')
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setLoading(false)
    }
  }, [request])

  useEffect(() => {
    let active = true
    request<Cart>('/cart').then(async (next) => {
      const ids = [...new Set(next.items.map((item) => item.restaurant_id))]
      const lookups = await Promise.all(ids.map(async (id) => {
        if (restaurantNames.current.has(id)) return true
        try {
          const restaurant = await request<{ name: string }>(`/restaurants/${encodeURIComponent(id)}`)
          restaurantNames.current.set(id, restaurant.name)
          return true
        } catch {
          restaurantNames.current.set(id, `Restaurant ${id}`)
          return false
        }
      }))
      if (!active) return
      setCart((current) => replaceCart(current, {
        ...next,
        items: next.items.map((item) => ({
          ...item,
          restaurant_name: restaurantNames.current.get(item.restaurant_id) ?? `Restaurant ${item.restaurant_id}`,
        })),
      }))
      setError(lookups.every(Boolean) ? '' : 'Some restaurant names could not be loaded; catalogue IDs are shown instead.')
    }).catch((cause) => {
      if (active) setError(errorMessage(cause))
    }).finally(() => {
      if (active) setLoading(false)
    })
    return () => { active = false }
  }, [refreshKey, request])

  const changeQuantity = async (dishId: string, quantity: number) => {
    setBusyDish(dishId)
    setError('')
    try {
      if (quantity < 1) {
        await request(`/cart/items/${encodeURIComponent(dishId)}`, { method: 'DELETE' })
      } else {
        await request(`/cart/items/${encodeURIComponent(dishId)}`, {
          method: 'PATCH',
          body: JSON.stringify({ quantity }),
        })
      }
      await refresh()
      onMutation()
    } catch (cause) {
      if (cause instanceof ApiError && cause.code === 'BUDGET_EXCEEDED') {
        const details = cause.details as { budget?: string; total?: string }
        setError(`${cause.message} Budget ${money(details.budget)}; proposed total ${money(details.total)}. Your cart was not changed.`)
      } else setError(errorMessage(cause))
    } finally {
      setBusyDish(null)
    }
  }

  const budget = Number(profile?.default_budget ?? 0)
  const total = Number(cart?.total ?? 0)
  const overBudget = budget > 0 && total > budget

  return (
    <aside className="cart-panel" aria-label="Shopping cart">
      <div className="cart-title">
        <div><span className="eyebrow">Your selection</span><h2><ShoppingBag size={19} /> Cart</h2></div>
        <span className="count-pill">{cart?.items.reduce((sum, item) => sum + item.quantity, 0) ?? 0}</span>
      </div>
      {profile && (
        <div className="restriction-summary">
          <span>{profile.diet}</span>
          {profile.allergens.length > 0 && <span>Avoid: {profile.allergens.join(', ')}</span>}
          {profile.default_budget !== null && <span>Budget: {money(profile.default_budget)}</span>}
        </div>
      )}
      {error && <p className="inline-error" role="alert">{error}</p>}
      {loading ? <p className="muted">Loading cart…</p> : !cart?.items.length ? (
        <div className="cart-empty"><ShoppingBag size={30} /><strong>Your cart is empty</strong><span>Ask Genie to find something delicious.</span></div>
      ) : (
        <>
          <div className="cart-items">
            {cart.items.map((item) => (
              <article className="cart-item" key={item.dish_id}>
                <div className="cart-item-title">
                  <div><strong>{item.name}</strong><small>{item.restaurant_name ?? item.restaurant_id} · {money(item.unit_price)} each</small></div>
                  <button className="icon-button remove-button" aria-label={`Remove ${item.name}`} disabled={busyDish === item.dish_id} onClick={() => void changeQuantity(item.dish_id, 0)}><Trash2 size={15} /></button>
                </div>
                <div className="cart-item-bottom">
                  <div className="quantity-control">
                    <button aria-label={`Decrease ${item.name}`} disabled={busyDish === item.dish_id} onClick={() => void changeQuantity(item.dish_id, item.quantity - 1)}><Minus size={13} /></button>
                    <span>{item.quantity}</span>
                    <button aria-label={`Increase ${item.name}`} disabled={busyDish === item.dish_id} onClick={() => void changeQuantity(item.dish_id, item.quantity + 1)}><Plus size={13} /></button>
                  </div>
                  <strong>{money(item.line_total)}</strong>
                </div>
                {item.allergens?.length > 0 && <small className="allergen-note">Catalogue declares: {item.allergens.join(', ')}. Cross-contact information is unavailable.</small>}
              </article>
            ))}
          </div>
          <div className="cart-totals">
            <div><span>Subtotal</span><span>{money(cart.subtotal)}</span></div>
            <div><span>Delivery</span><span>{money(cart.delivery_fee)}</span></div>
            <div className="total"><strong>Total</strong><strong>{money(cart.total)}</strong></div>
            {profile?.default_budget !== null && profile?.default_budget !== undefined && (
              <div className={overBudget ? 'budget-warning' : ''}>
                <span>{overBudget ? 'Over budget' : 'Budget remaining'}</span>
                <span>{money(budget - total)}</span>
              </div>
            )}
          </div>
        </>
      )}
      <p className="cart-footnote">Prices and restrictions are verified by the catalogue at checkout.</p>
    </aside>
  )
}
