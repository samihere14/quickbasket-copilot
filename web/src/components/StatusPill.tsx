import { ThreadStatus } from '../lib/types'

export function StatusPill({ status }: { status: ThreadStatus | 'ok' | 'error' | 'running' }) {
  const map: Record<string, { label: string; cls: string }> = {
    idle: { label: 'Idle', cls: 'pill-idle' },
    running: { label: 'Running', cls: 'pill-running' },
    awaiting_approval: { label: 'Awaiting approval', cls: 'pill-awaiting' },
    flagged: { label: 'Flagged', cls: 'pill-flagged' },
    ok: { label: 'Done', cls: 'pill-ok' },
    error: { label: 'Error', cls: 'pill-flagged' },
  }
  const s = map[status] || map.idle
  return (
    <span className={`pill ${s.cls}`} aria-label={`Status: ${s.label}`}>
      <span className="pill-dot" aria-hidden="true" />
      {s.label}
    </span>
  )
}
