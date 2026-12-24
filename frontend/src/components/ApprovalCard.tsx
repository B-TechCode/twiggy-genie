import { Check, Clock3, X } from 'lucide-react'
import type { ApprovalPreview } from '../types'
import { localTime, money } from '../utils/format'
import { approvalIsExpired, canSubmitApproval } from '../utils/state'

interface ApprovalCardProps {
  preview: ApprovalPreview
  busy: boolean
  onDecide: (approved: boolean) => void
}

export function ApprovalCard({ preview, busy, onDecide }: ApprovalCardProps) {
  const expired = approvalIsExpired(preview.confirmation_expires_at)
  return (
    <section className="approval-card" aria-label="Order approval preview">
      <div className="card-heading">
        <div>
          <span className="eyebrow">Review before ordering</span>
          <h3>Order preview</h3>
        </div>
        {preview.confirmation_expires_at && (
          <span className="expiry"><Clock3 size={14} /> Expires {localTime(preview.confirmation_expires_at)}</span>
        )}
      </div>
      <div className="approval-items">
        {preview.items.map((item, index) => (
          <div className="approval-row" key={`${item.dish_id ?? item.dish_name ?? item.name}-${index}`}>
            <div>
              <strong>{item.dish_name ?? item.name ?? 'Catalogue item'}</strong>
              <small>{item.restaurant_name ?? item.restaurant_id ?? 'Restaurant'} · Qty {item.quantity}</small>
            </div>
            <span>{money(item.line_total ?? Number(item.unit_price ?? 0) * item.quantity)}</span>
          </div>
        ))}
      </div>
      <div className="price-row"><span>Subtotal</span><span>{money(preview.subtotal ?? preview.total)}</span></div>
      <div className="price-row"><span>Delivery</span><span>{money(preview.delivery_fee ?? 0)}</span></div>
      <div className="price-row total"><span>Total</span><span>{money(preview.total)}</span></div>
      <p className="approval-address"><strong>Deliver to</strong><br />{preview.delivery_address}</p>
      <p className="muted">Estimated delivery: {preview.estimated_delivery_at_local ?? `${preview.estimated_delivery_minutes} min`}</p>
      {preview.requires_second_approval && (
        <p className="notice">Orders above ₹2,000 need a second separate approval. The first approval will not place the order.</p>
      )}
      {preview.allergen_note && <p className="allergen-note">{preview.allergen_note}</p>}
      <div className="approval-actions">
        <button type="button" className="button-secondary" disabled={busy} onClick={() => onDecide(false)}>
          <X size={16} /> Reject
        </button>
        <button type="button" className="button-primary" disabled={!canSubmitApproval(busy, preview.confirmation_expires_at)} onClick={() => onDecide(true)}>
          <Check size={16} /> {busy ? 'Processing…' : expired ? 'Preview expired' : preview.second_approval_pending ? 'Approve this order again' : 'Confirm order'}
        </button>
      </div>
    </section>
  )
}
