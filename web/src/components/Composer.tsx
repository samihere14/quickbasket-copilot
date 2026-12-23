import { useState } from 'react'

export function Composer({
  disabled,
  disabledReason,
  onSend,
  draft,
  setDraft,
}: {
  disabled?: boolean
  disabledReason?: string
  onSend: (text: string) => void
  draft: string
  setDraft: (v: string) => void
}) {
  const [local, setLocal] = useState('')
  const value = draft ?? local
  const setValue = setDraft ?? setLocal

  function submit() {
    const t = value.trim()
    if (!t || disabled) return
    onSend(t)
    setValue('')
  }

  return (
    <div className="composer">
      <div className="composer-inner">
        <label className="composer-label" htmlFor="composer-input">Message</label>
        <div className="composer-box">
          <textarea
            id="composer-input"
            className="composer-input"
            rows={2}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder={disabled ? (disabledReason || 'Composer unavailable') : 'Ask about an order, product, or refund…'}
            disabled={disabled}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                submit()
              }
            }}
          />
          <button type="button" className="btn btn-primary composer-send" onClick={submit} disabled={disabled || !value.trim()} aria-label="Send message">
            Send
          </button>
        </div>
        <div className="composer-hint">
          <span>{disabledReason ? disabledReason : <><kbd>Enter</kbd> sends · <kbd>Shift</kbd> + <kbd>Enter</kbd> for a new line</>}</span>
          <span>Staff workspace — responses use store data &amp; guardrails.</span>
        </div>
      </div>
    </div>
  )
}
