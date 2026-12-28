import { useState } from 'react'
import { Order, Product } from '../lib/types'
import { OrderView } from './OrderView'
import { ProductList } from './ProductList'

type Tab = 'order' | 'products' | 'audit'

export function InspectorDrawer({
  tab,
  setTab,
  orderId,
  setOrderId,
  order,
  orderLoading,
  orderError,
  onLookupOrder,
  productQuery,
  setProductQuery,
  products,
  onSearchProducts,
  auditContent,
}: {
  tab: Tab
  setTab: (t: Tab) => void
  orderId: string
  setOrderId: (v: string) => void
  order?: Order | null
  orderLoading?: boolean
  orderError?: string | null
  onLookupOrder: () => void
  productQuery: string
  setProductQuery: (v: string) => void
  products: Product[]
  onSearchProducts: () => void
  auditContent: React.ReactNode
}) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', minHeight: 0, height: '100%' }}>
      <div className="panel-header">
        <div>
          <h2 className="panel-title">Inspector</h2>
          <p className="panel-sub">Order, product, and audit details.</p>
        </div>
      </div>
      <div className="inspector-tabs" role="tablist" aria-label="Inspector tabs">
        {(['order', 'products', 'audit'] as Tab[]).map((t) => (
          <button
            key={t}
            role="tab"
            aria-selected={tab === t}
            className={`inspector-tab ${tab === t ? 'active' : ''}`}
            onClick={() => setTab(t)}
            type="button"
          >
            {t === 'order' ? 'Order' : t === 'products' ? 'Products' : 'Audit log'}
          </button>
        ))}
      </div>
      <div className="inspector-body">
        {tab === 'order' && (
          <div>
            <label className="field-label" htmlFor="order-lookup">Order ID</label>
            <div className="field-row">
              <input id="order-lookup" className="field-input mono" value={orderId} onChange={(e) => setOrderId(e.target.value)} placeholder="QB-1001" />
              <button type="button" className="btn" onClick={onLookupOrder}>Look up</button>
            </div>
            <OrderView order={order} loading={orderLoading} error={orderError} />
          </div>
        )}
        {tab === 'products' && (
          <div>
            <label className="field-label" htmlFor="product-search">Search products</label>
            <div className="field-row">
              <input id="product-search" className="field-input" value={productQuery} onChange={(e) => setProductQuery(e.target.value)} placeholder="milk, rice, F-102…" onKeyDown={(e) => { if (e.key === 'Enter') onSearchProducts() }} />
              <button type="button" className="btn" onClick={onSearchProducts}>Search</button>
            </div>
            <div style={{ marginTop: 16 }}>
              <ProductList products={products} query={productQuery} />
            </div>
          </div>
        )}
        {tab === 'audit' && auditContent}
      </div>
    </div>
  )
}
