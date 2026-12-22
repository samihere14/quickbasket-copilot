import { ThreadSummary, shortId } from '../lib/types'
import { copyText } from '../lib/utils'
import { StatusPill } from './StatusPill'

export function ThreadList({
  threads,
  activeId,
  onSelect,
  onNew,
}: {
  threads: ThreadSummary[]
  activeId?: string | null
  onSelect: (id: string) => void
  onNew: () => void
}) {
  return (
    <div className="thread-list-wrap">
      <div className="rail-top">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">Q</div>
          <div>
            <p className="brand-name">QuickBasket</p>
            <p className="brand-sub">Support operations</p>
          </div>
        </div>
        <button className="btn btn-primary" style={{ width: '100%' }} onClick={onNew} type="button">
          New conversation
        </button>
      </div>
      <div className="rail-section-head">
        <p className="section-label">Conversations</p>
      </div>
      <ul className="thread-list" aria-label="Conversations">
        {threads.length === 0 && (
          <li className="empty-inline" style={{ padding: '16px 8px' }}>No conversations yet.</li>
        )}
        {threads.map((t) => (
          <li key={t.thread_id}>
            <button
              type="button"
              className={`thread-item ${activeId === t.thread_id ? 'active' : ''}`}
              onClick={() => onSelect(t.thread_id)}
              aria-current={activeId === t.thread_id ? 'true' : undefined}
            >
              <div className="thread-row">
                <p className="thread-title" title={t.title}>{t.title || 'New conversation'}</p>
                <StatusPill status={t.status} />
              </div>
              <div className="thread-meta">
                <span className="thread-id" title={t.thread_id}>{shortId(t.thread_id)}</span>
                <button
                  type="button"
                  className="copy-id-btn"
                  onClick={(e) => { e.stopPropagation(); void copyText(t.thread_id) }}
                  aria-label={`Copy full thread id ${t.thread_id}`}
                  title="Copy full thread ID"
                >
                  Copy ID
                </button>
              </div>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
