import { Order, formatRs } from '../lib/types'

export function OrderView({ order, loading, error }: { order?: Order | null; loading?: boolean; error?: string | null }) {
  if (loading) {
    return <div className="result-card"><div className="result-card-body"><div className="skeleton skel-line" style={{width:'40%'}}/><div className="skeleton skel-line"/><div className="skeleton skel-line"/><div className="skeleton skel-block"/></div></div>
  }
  if (error) {
    return <div className="notice notice-error" role="status"><p className="notice-title">Order not found</p><p>{error}</p></div>
  }
  if (!order) {
    return <div className="empty-inline">Enter an order ID to inspect it. The agent’s lookups appear here too.</div>
  }
  return (
    <div className="result-card">
      <div className="result-card-header">
        <h3 className="result-card-title">Order {order.order_id}</h3>
        <span className="pill pill-idle" style={{ textTransform: 'capitalize' }}>{order.status.replace(/_/g, ' ')}</span>
      </div>
      <div className="result-card-body">
        <div className="kv">
          <div className="kv-k">Customer</div><div className="kv-v">{order.customer_name}</div>
          <div className="kv-k">Phone</div><div className="kv-v mono">{order.phone}</div>
          <div className="kv-k">Area</div><div className="kv-v">{order.area}</div>
          <div className="kv-k">Placed</div><div className="kv-v tabular">{order.placed_on}</div>
          <div className="kv-k">Delivered</div><div className="kv-v tabular">{order.delivered_on || '—'}</div>
          <div className="kv-k">Note</div><div className="kv-v">{order.note || '—'}</div>
          <div className="kv-k">Total</div><div className="kv-v tabular" style={{ fontWeight: 600 }}>{formatRs(order.total)}</div>
          <div className="kv-k">Delivery fee</div><div className="kv-v tabular">{formatRs(order.delivery_fee)}</div>
        </div>
        <div className="divider" />
        <div className="slip-items-label">Items</div>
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
    </div>
  )
}
