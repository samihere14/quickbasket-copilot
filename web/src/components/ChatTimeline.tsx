import { ChatMessage, ToolTraceItem, PendingApproval, Order } from '../lib/types'
import { ToolTrace } from './ToolTrace'
import { RefundSlip, SlipDecision } from './RefundSlip'

function renderText(text: string, onOrderClick?: (id: string) => void) {
  const parts = text.split(/(QB-\d{4})/g)
  return parts.map((part, i) => {
    if (/^QB-\d{4}$/.test(part) && onOrderClick) {
      return (
        <button
          key={i}
          type="button"
          className="inline-order-id"
          onClick={() => onOrderClick(part)}
          title={`Open ${part} in inspector`}
        >
          {part}
        </button>
      )
    }
    return <span key={i}>{part}</span>
  })
}

export function ChatTimeline({
  messages,
  traces,
  pendingApproval,
  approvalOrder,
  approvalSubmitting,
  approvalDecided,
  onDecide,
  showThinking,
  onOrderClick,
}: {
  messages: ChatMessage[]
  traces: ToolTraceItem[]
  pendingApproval?: PendingApproval | null
  approvalOrder?: Order | null
  approvalSubmitting?: boolean
  approvalDecided?: { decision: 'approve' | 'reject'; reason: string; staff_name: string } | null
  onDecide: (d: SlipDecision) => void
  showThinking?: boolean
  onOrderClick?: (orderId: string) => void
}) {
  const lastAssistant = [...messages].map((m, i) => ({ m, i })).reverse().find(x => x.m.role === 'assistant')?.i ?? -1
  const lastUser = [...messages].map((m, i) => ({ m, i })).reverse().find(x => x.m.role === 'user')?.i ?? -1
  const showTracesBeforeLastAssistant = traces.length > 0 && lastUser > lastAssistant
  const showTracesAtEnd = traces.length > 0 && !showTracesBeforeLastAssistant

  const toolBlock = traces.length > 0 ? (
    <div className="trace-group" aria-label="Tool activity">
      <div className="message-label copilot" style={{ marginBottom: 8 }}>Tool activity</div>
      {traces.map((t) => <ToolTrace key={t.id} trace={t} />)}
    </div>
  ) : null

  return (
    <div className="chat-timeline" aria-label="Conversation">
      {messages.map((m, i) => (
        <div key={m.id}>
          <div className={`message ${m.role === 'user' ? 'message-staff' : 'message-copilot'}`}>
            <div className={`message-label ${m.role === 'user' ? 'staff' : 'copilot'}`}>
              {m.role === 'user' ? 'Staff' : 'Copilot'}
            </div>
            <div className="message-body">{renderText(m.text, onOrderClick)}</div>
            {m.time && <div className="message-meta">{m.time}</div>}
          </div>
          {showTracesBeforeLastAssistant && i === lastUser ? toolBlock : null}
        </div>
      ))}

      {showTracesAtEnd ? toolBlock : null}

      {showThinking && (
        <div className="message message-copilot" aria-live="polite">
          <div className="message-label copilot">Copilot</div>
          <div className="message-body muted">Checking details and store policy...</div>
        </div>
      )}

      {pendingApproval && (
        <RefundSlip
          approval={pendingApproval}
          order={approvalOrder}
          submitting={approvalSubmitting}
          decided={approvalDecided}
          onDecide={onDecide}
        />
      )}
    </div>
  )
}
