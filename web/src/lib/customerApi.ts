export interface LoginResponse {
  token: string
  customer_id: string
  name: string
}

export interface TicketSummary {
  ticket_id: string
  status: string
  summary: string
  order_id: string | null
  staff_reply: string | null
}

export interface ChatResponse {
  chat_id: string
  reply: string
  sources: string[]
  ticket: {
    ticket_id: string
    status: string
  } | null
}

async function request<T>(path: string, init: RequestInit = {}, token?: string): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((init.headers as Record<string, string>) || {}),
  }
  if (token) {
    headers['Authorization'] = `Bearer ${token}`
  }

  const res = await fetch(path, { ...init, headers })
  let data: any = null
  try {
    data = await res.json()
  } catch {
    // ignore non-JSON body
  }

  if (!res.ok) {
    const msg =
      (typeof data?.detail === 'string' && data.detail) ||
      data?.detail?.message ||
      data?.message ||
      `Request failed (${res.status})`
    const err = new Error(msg) as Error & { status?: number }
    err.status = res.status
    throw err
  }
  return data as T
}

export const customerApi = {
  login: (customer_id: string, last4: string) =>
    request<LoginResponse>('/api/login', {
      method: 'POST',
      body: JSON.stringify({ customer_id, last4 }),
    }),

  logout: (token: string) =>
    request<{ ok: boolean }>('/api/logout', { method: 'POST' }, token),

  chat: (token: string, chat_id: string, message: string) =>
    request<ChatResponse>(
      '/api/chat',
      {
        method: 'POST',
        body: JSON.stringify({ chat_id, message }),
      },
      token,
    ),

  tickets: (token: string) =>
    request<{ tickets: TicketSummary[] }>('/api/tickets', { method: 'GET' }, token),
}