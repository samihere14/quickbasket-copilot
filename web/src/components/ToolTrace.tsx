import { ToolTraceItem } from '../lib/types'
import { useState } from 'react'

export function ToolTrace({ trace }: { trace: ToolTraceItem }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="tool-trace">
      <button
        type="button"
        className="trace-toggle"
        onClick={() => setOpen(v => !v)}
        aria-expanded={open}
        aria-label={`${trace.tool} tool trace`}
      >
        <span className="trace-chevron" aria-hidden="true">{open ? '▾' : '▸'}</span>
        <span className="trace-name">{trace.tool}</span>
        <span className={`trace-state ${trace.state}`}>
          {trace.state === 'running' ? 'Running' : trace.state === 'ok' ? 'Done' : 'Error'}
        </span>
        <span className="trace-ms">{trace.ms != null ? `${trace.ms} ms` : trace.state === 'running' ? '…' : ''}</span>
      </button>
      {open && (
        <div className="trace-body">
          <div className="trace-block">
            <div className="trace-block-label">Input</div>
            <pre className="trace-json">{JSON.stringify(trace.args ?? {}, null, 2)}</pre>
          </div>
          {trace.state !== 'running' && (
            <div className="trace-block">
              <div className="trace-block-label">Result</div>
              <pre className="trace-json">{JSON.stringify(trace.result ?? {}, null, 2)}</pre>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
