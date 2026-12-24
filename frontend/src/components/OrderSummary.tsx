import { MapPin } from 'lucide-react'
import type { Order } from '../types'
import { localTime, money } from '../utils/format'

export function OrderSummary({ order }: { order: Order }) {
  return (
    <>
      <div className="delivery-note">
        <MapPin size={17} />
        <span>
          <strong>Delivery address</strong><br />
          {order.delivery_address}
          {order.status !== 'CANCELLED' && order.expected_delivery_at && (
            <small>Estimated delivery: {localTime(order.expected_delivery_at)}</small>
          )}
        </span>
      </div>
      <div className="cart-totals">
        <div><span>Subtotal</span><span>{money(order.subtotal)}</span></div>
        <div><span>Delivery</span><span>{money(order.delivery_fee)}</span></div>
        <div className="total"><strong>Order total</strong><strong>{money(order.total)}</strong></div>
      </div>
    </>
  )
}
