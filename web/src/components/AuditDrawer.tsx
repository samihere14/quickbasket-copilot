import { useMemo, useState } from 'react'
import { AuditEntry } from '../lib/types'
import { formatIsoTime } from '../lib/utils'

export function AuditDrawer({ entries }: { entries: AuditEntry[] }) {
  const [filter, setFilter] = useState<string>('all')
  const [expanded, setExpanded] = useState<Record<number, boolean>>({})

  const types = useMemo(() => ['all', ...Array.from(new Set(entries.map(e => e.event)))], [entries])
  const filtered = useMemo(() => entries.filter(e => filter === 'all' ? true : e.event === filter), [entries, filter])

  return (
    <div>
      <div style={{ marginBottom: 12 }}>
        <label className="field-label" htmlFor="audit-filter">Filter by event</label>
        <select id="audit-filter" className="field-input" value={filter} onChange={(e) => setFilter(e.target.value)}>
          {types.map(t => <option key={t} value={t}>{t === 'all' ? 'All events' : t}</option>)}
        </select>
      </div>
      {filtered.length === 0 ? (
        <div className="empty-inline">No audit events yet for this conversation.</div>
      ) : (
        <ul className="audit-list" aria-label="Audit events">
          {filtered.map((e, i) => (
            <li key={i} className="audit-item">
              <div className="audit-top">
                <span className="audit-event">{e.event}</span>
                <span className="audit-time">{formatIsoTime(e.time)}</span>
              </div>
              <div className="audit-detail">
                {e.tool ? <><strong>tool</strong> {e.tool} · </> : null}
                {typeof e.ms === 'number' ? <><strong>{e.ms} ms</strong> · </> : null}
                {e.decision ? <><strong>decision</strong> {e.decision} · </> : null}
                {e.rule ? <><strong>rule</strong> {e.rule} · </> : null}
                {e.level ? <><strong>level</strong> {e.level}</> : null}
              </div>
              <button type="button" className="audit-json-toggle" onClick={() => setExpanded(x => ({ ...x, [i]: !x[i] }))}>
                {expanded[i] ? 'Hide raw JSON' : 'Show raw JSON'}
              </button>
              {expanded[i] && <pre className="trace-json audit-json">{JSON.stringify(e, null, 2)}</pre>}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
