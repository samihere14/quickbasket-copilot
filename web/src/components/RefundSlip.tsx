import { useState } from 'react'
import { Order, PendingApproval, formatRs } from '../lib/types'

export type SlipDecision = { decision: 'approve' | 'reject'; reason: string; staff_name: string }

export function RefundSlip({
  approval,
  order,
  submitting,
  decided,
  onDecide,
}: {
  approval: PendingApproval
  order?: Order | null
  submitting?: boolean
  decided?: { decision: 'approve' | 'reject'; reason: string; staff_name: string } | null
  onDecide: (d: SlipDecision) => void
}) {
  const [reason, setReason] = useState('')
  const [staffName] = useState('Aisha (Demo staff)')
  const amount = approval.amount ?? 0
  const orderId = approval.order_id || (approval.args?.order_id as string) || '—'
  const sku = approval.sku || (approval.args?.sku as string) || '—'
  const reasonText = approval.reason || (approval.args?.reason as string) || '—'

  const item = order?.items.find(i => i.sku.toUpperCase() === String(sku).toUpperCase())
  const canSubmit = reason.trim().length > 0 && !submitting && !decided

  return (
    <div className="refund-slip" aria-label="Refund approval slip">
      <div className="slip-perf" aria-hidden="true" />
      <div className="slip-header">
        <div>
          <p className="slip-kicker">Refund approval slip</p>
          <h3 className="slip-title">Staff decision required</h3>
        </div>
        <span className={`slip-badge ${decided ? decided.decision : ''}`}>
          {decided ? (decided.decision === 'approve' ? 'Approved' : 'Rejected') : 'Awaiting staff'}
        </span>
      </div>

      <div className="slip-body">
        <div className="slip-grid">
          <div>
            <div className="slip-field">
              <div className="slip-label">Order</div>
              <div className="slip-value mono">{orderId}</div>
            </div>
            <div className="slip-field">
              <div className="slip-label">Customer / area</div>
              <div className="slip-value">{order ? `${order.customer_name} — ${order.area}` : 'Loading order details…'}</div>
            </div>
            <div className="slip-field">
              <div className="slip-label">Item</div>
              <div className="slip-value">{item ? `${item.name} (${item.sku})` : sku}</div>
            </div>
          </div>
          <div className="slip-amount-box">
            <div className="slip-amount-label">Refund amount</div>
            <div className="slip-amount">{formatRs(amount)}</div>
            <div className="slip-amount-note">Item line total. Delivery fee not refunded.</div>
          </div>
        </div>

        {order && (
          <div className="slip-items">
            <div className="slip-items-label">Order items</div>
            {order.items.map((it) => (
              <div className="slip-item-row" key={it.sku}>
                <div>
                  <span>{it.name}</span>{' '}
                  <span className="sku">({it.sku} × {it.qty})</span>
                </div>
                <div className="amt">{formatRs(it.line_total)}</div>
              </div>
            ))}
          </div>
        )}

        <div className="slip-reason-box">
          <div className="slip-label">Reason proposed by agent</div>
          <div className="slip-value">{reasonText}</div>
        </div>
      </div>

      {!decided && (
        <div className="slip-actions">
          <div>
            <label className="slip-input-label" htmlFor={`reason-${approval.approval_id}`}>
              Staff reason (required for audit trail)
            </label>
            <textarea
              id={`reason-${approval.approval_id}`}
              className="slip-input"
              rows={2}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. Verified damaged milk on delivery photo"
              disabled={!!submitting}
            />
            <div className="slip-hint">Signed in as <strong>{staffName}</strong> (demo identity, recorded with the decision).</div>
          </div>
          <div className="slip-action-row">
            <button
              type="button"
              className="btn btn-primary"
              disabled={!canSubmit}
              onClick={() => onDecide({ decision: 'approve', reason: reason.trim(), staff_name: staffName })}
            >
              {submitting ? 'Submitting decision…' : `Approve refund of ${formatRs(amount)}`}
            </button>
            <button
              type="button"
              className="btn btn-danger"
              disabled={!canSubmit}
              onClick={() => onDecide({ decision: 'reject', reason: reason.trim(), staff_name: staffName })}
            >
              {submitting ? 'Submitting decision…' : 'Reject refund'}
            </button>
          </div>
        </div>
      )}

      {decided && (
        <div className={`slip-decision ${decided.decision}`}>
          <span className={`stamp ${decided.decision}`} aria-hidden="true">
            {decided.decision === 'approve' ? 'Approved' : 'Rejected'}
          </span>
          <div className="slip-decision-body">
            <div><strong>{decided.decision === 'approve' ? 'Refund approved' : 'Refund rejected'}</strong> by {decided.staff_name}</div>
            <div style={{ marginTop: 4, color: 'var(--ink-muted)' }}>Reason: {decided.reason}</div>
          </div>
        </div>
      )}
    </div>
  )
}
