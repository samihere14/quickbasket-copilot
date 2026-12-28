import React, { useEffect, useRef, useState } from 'react'
import { customerApi, type TicketSummary } from './lib/customerApi'
import './styles/customer.css'

interface Session {
  token: string
  customer_id: string
  name: string
}

interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  text: string
  sources?: string[]
  ticket?: { ticket_id: string; status: string } | null
}

const SESSION_KEY = 'qb_customer_session'

function makeChatId() {
  return `chat-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`
}

export default function App() {
  const [session, setSession] = useState<Session | null>(() => {
    try {
      const raw = sessionStorage.getItem(SESSION_KEY)
      return raw ? (JSON.parse(raw) as Session) : null
    } catch {
      return null
    }
  })

  // Login form state (W1)
  const [customerId, setCustomerId] = useState('')
  const [last4, setLast4] = useState('')
  const [loginError, setLoginError] = useState<string | null>(null)
  const [loggingIn, setLoggingIn] = useState(false)

  // App tabs & chat state (W2–W7)
  const [tab, setTab] = useState<'chat' | 'tickets'>('chat')
  const [chatId, setChatId] = useState<string>(() => makeChatId())
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [chatError, setChatError] = useState<string | null>(null)

  // Tickets state (W5)
  const [tickets, setTickets] = useState<TicketSummary[]>([])
  const [loadingTickets, setLoadingTickets] = useState(false)
  const [ticketsError, setTicketsError] = useState<string | null>(null)

  const bottomRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, sending])

  useEffect(() => {
    if (session && tab === 'tickets') {
      void loadTickets(session.token)
    }
  }, [session, tab])

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault()
    setLoginError(null)
    if (!customerId.trim() || last4.trim().length !== 4) {
      setLoginError('Please enter your customer ID and the last 4 digits of your phone number.')
      return
    }
    setLoggingIn(true)
    try {
      const res = await customerApi.login(customerId.trim(), last4.trim())
      setSession(res)
      sessionStorage.setItem(SESSION_KEY, JSON.stringify(res))
      setMessages([])
      setChatId(makeChatId())
      setTab('chat')
      setCustomerId('')
      setLast4('')
    } catch (err: any) {
      setLoginError(err?.message || 'Wrong customer ID or digits.')
    } finally {
      setLoggingIn(false)
    }
  }

  async function handleLogout() {
    if (session) {
      try {
        await customerApi.logout(session.token)
      } catch {
        // clear locally even if backend token already expired
      }
    }
    sessionStorage.removeItem(SESSION_KEY)
    setSession(null)
    setMessages([])
    setTickets([])
    setChatError(null)
    setTab('chat')
  }

  function handleNewChat() {
    setChatId(makeChatId())
    setMessages([])
    setChatError(null)
    setTab('chat')
  }

  async function sendMessage(text: string) {
    if (!session || sending) return
    const clean = text.trim()
    if (!clean) return

    setChatError(null)
    setSending(true)
    setMessages((prev) => [...prev, { id: `u-${Date.now()}`, role: 'user', text: clean }])
    setInput('')

    try {
      const res = await customerApi.chat(session.token, chatId, clean)
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          text: res.reply,
          sources: res.sources || [],
          ticket: res.ticket || null,
        },
      ])
    } catch (err: any) {
      if (err?.status === 401) {
        await handleLogout()
        setLoginError('Your session expired. Please log in again.')
        return
      }
      setChatError(err?.message || 'Could not send message. Please try again.')
    } finally {
      setSending(false)
    }
  }

  async function loadTickets(token: string) {
    setLoadingTickets(true)
    setTicketsError(null)
    try {
      const res = await customerApi.tickets(token)
      setTickets(res.tickets || [])
    } catch (err: any) {
      if (err?.status === 401) {
        await handleLogout()
        setLoginError('Your session expired. Please log in again.')
        return
      }
      setTicketsError(err?.message || 'Failed to load tickets.')
    } finally {
      setLoadingTickets(false)
    }
  }

  // W1: Login screen
  if (!session) {
    return (
      <div className="qb-page">
        <div className="qb-card">
          <div className="qb-brand">
            <div className="qb-logo">QB</div>
            <div>
              <h1>QuickBasket Support</h1>
              <p className="qb-muted">Log in to chat with our customer assistant</p>
            </div>
          </div>

          {loginError && <div className="qb-error">{loginError}</div>}

          <form onSubmit={handleLogin}>
            <div className="qb-field">
              <label htmlFor="customer-id">Customer ID</label>
              <input
                id="customer-id"
                type="text"
                placeholder="e.g. C-101"
                value={customerId}
                onChange={(e) => setCustomerId(e.target.value)}
                autoComplete="username"
              />
            </div>

            <div className="qb-field">
              <label htmlFor="last4">Last 4 digits of phone number</label>
              <input
                id="last4"
                type="text"
                inputMode="numeric"
                maxLength={4}
                placeholder="e.g. 4567"
                value={last4}
                onChange={(e) => setLast4(e.target.value.replace(/\D/g, '').slice(0, 4))}
                autoComplete="off"
              />
            </div>

            <button
              type="submit"
              className="qb-btn qb-btn-primary qb-btn-full"
              disabled={loggingIn}
            >
              {loggingIn ? 'Logging in…' : 'Log in'}
            </button>
          </form>
        </div>
      </div>
    )
  }

  // W2–W8: Customer Web Chat & My Tickets
  return (
    <div className="qb-shell">
      <header className="qb-header">
        <div className="qb-brand" style={{ marginBottom: 0 }}>
          <div className="qb-logo">QB</div>
          <div>
            <h1>QuickBasket Support</h1>
            <p className="qb-muted">
              {session.name} ({session.customer_id})
            </p>
          </div>
        </div>

        <div className="qb-header-actions">
          <button type="button" className="qb-btn qb-btn-secondary" onClick={handleNewChat}>
            New chat
          </button>
          <button type="button" className="qb-btn qb-btn-danger" onClick={() => void handleLogout()}>
            Log out
          </button>
        </div>
      </header>

      <nav className="qb-tabs" aria-label="Views">
        <button
          type="button"
          className={`qb-tab ${tab === 'chat' ? 'active' : ''}`}
          onClick={() => setTab('chat')}
        >
          Chat
        </button>
        <button
          type="button"
          className={`qb-tab ${tab === 'tickets' ? 'active' : ''}`}
          onClick={() => setTab('tickets')}
        >
          My tickets
        </button>
      </nav>

      {tab === 'chat' ? (
        <>
          <main className="qb-messages">
            {messages.length === 0 && (
              <div className="qb-empty">
                Ask about delivery fees, refund policies, your orders, or request a refund.
              </div>
            )}

            {messages.map((m) => (
              <div
                key={m.id}
                className={`qb-msg ${m.role === 'user' ? 'qb-msg-user' : 'qb-msg-assistant'}`}
              >
                <div>{m.text}</div>

                {/* W3: Sources shown under each assistant answer */}
                {m.role === 'assistant' && m.sources && m.sources.length > 0 && (
                  <div className="qb-sources">
                    <strong>Sources:</strong> {m.sources.join(' · ')}
                  </div>
                )}

                {/* W4: Ticket number and status shown when created */}
                {m.role === 'assistant' && m.ticket && (
                  <div className="qb-ticket-badge">
                    Ticket {m.ticket.ticket_id} · {m.ticket.status}
                  </div>
                )}
              </div>
            ))}

            {sending && <div className="qb-typing">Assistant is typing…</div>}
            <div ref={bottomRef} />
          </main>

          <footer className="qb-composer">
            {chatError && <div className="qb-error">{chatError}</div>}

            <form
              className="qb-composer-row"
              onSubmit={(e) => {
                e.preventDefault()
                void sendMessage(input)
              }}
            >
              <input
                type="text"
                placeholder="Type your message…"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                disabled={sending}
              />
              <button
                type="submit"
                className="qb-btn qb-btn-primary"
                disabled={sending || !input.trim()}
              >
                Send
              </button>
            </form>

            <div className="qb-composer-tools">
              {/* W6: Talk to a person button */}
              <button
                type="button"
                className="qb-btn qb-btn-secondary"
                disabled={sending}
                onClick={() => void sendMessage('I want to talk to a real person please.')}
              >
                Talk to a person
              </button>
              <span className="qb-muted">Chat ID: {chatId}</span>
            </div>
          </footer>
        </>
      ) : (
        <main className="qb-tickets">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <h2 style={{ margin: 0, fontSize: '1.05rem' }}>My tickets</h2>
            <button
              type="button"
              className="qb-btn qb-btn-secondary"
              disabled={loadingTickets}
              onClick={() => void loadTickets(session.token)}
            >
              {loadingTickets ? 'Refreshing…' : 'Refresh'}
            </button>
          </div>

          {ticketsError && <div className="qb-error">{ticketsError}</div>}

          {!loadingTickets && tickets.length === 0 && (
            <div className="qb-empty">You do not have any support tickets yet.</div>
          )}

          {tickets.map((t) => (
            <div key={t.ticket_id} className="qb-ticket-card">
              <div className="qb-ticket-top">
                <strong>
                  {t.ticket_id}
                  {t.order_id ? ` · ${t.order_id}` : ''}
                </strong>
                <span className="qb-status">{t.status}</span>
              </div>
              <p className="qb-ticket-summary">{t.summary}</p>
              {t.staff_reply && (
                <div className="qb-staff-reply">
                  <strong>Staff reply:</strong> {t.staff_reply}
                </div>
              )}
            </div>
          ))}
        </main>
      )}
    </div>
  )
}