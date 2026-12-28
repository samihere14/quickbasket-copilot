import { Product, formatRs } from '../lib/types'

export function ProductList({ products, query }: { products: Product[]; query: string }) {
  if (!query.trim()) {
    return <div className="empty-inline">Search by product name or SKU (e.g. “milk”, “F-102”).</div>
  }
  if (products.length === 0) {
    return <div className="notice" role="status"><p className="notice-title">No results</p><p>No products matched “{query}”. Try a different name or SKU.</p></div>
  }
  return (
    <ul className="product-list" aria-label="Product results">
      {products.map((p) => (
        <li key={p.sku} className="product-item">
          <div>
            <p className="product-name">{p.name}</p>
            <div className="product-meta">
              <span className="mono">{p.sku}</span>
              <span>{p.category}</span>
              <span className={`stock-pill ${p.in_stock ? 'stock-in' : 'stock-out'}`}>{p.in_stock ? 'In stock' : 'Out of stock'}</span>
            </div>
          </div>
          <div className="product-price">{formatRs(p.price)}</div>
        </li>
      ))}
    </ul>
  )
}
