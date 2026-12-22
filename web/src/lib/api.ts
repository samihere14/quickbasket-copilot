import type { AuditEntry, Order, Product, SseEvent, ThreadDetail, ThreadSummary } from './types'

async function http<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  })
  if (!res.ok) {
    let detail: any = null
    try { detail = await res.json() } catch { /* ignore */ }
    const err: any = new Error(detail?.detail?.message || detail?.message || `Request failed (${res.status})`)
    err.status = res.status
    err.code = detail?.detail?.code || detail?.code
    err.detail = detail?.detail || detail
    throw err
  }
  return res.json() as Promise<T>
}

export const api = {
  health: () => http<{ ok: boolean }>('/api/health'),
  listThreads: () => http<ThreadSummary[]>('/api/threads'),
  createThread: () => http<ThreadDetail>('/api/threads', { method: 'POST' }),
  getThread: (id: string) => http<ThreadDetail>(`/api/threads/${encodeURIComponent(id)}`),
  getAudit: (id: string) => http<AuditEntry[]>(`/api/threads/${encodeURIComponent(id)}/audit`),
  getOrder: (id: string) => http<Order>(`/api/orders/${encodeURIComponent(id)}`),
  getProducts: (q: string) => http<Product[]>(`/api/products?q=${encodeURIComponent(q)}`),
}

export async function streamSse(
  path: string,
  body: unknown,
  onEvent: (evt: SseEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
  if (!res.ok) {
    let detail: any = null
    try { detail = await res.json() } catch { /* ignore */ }
    const err: any = new Error(detail?.detail?.message || detail?.message || `Request failed (${res.status})`)
    err.status = res.status
    err.code = detail?.detail?.code || detail?.code
    err.detail = detail?.detail || detail
    throw err
  }
  if (!res.body) throw new Error('No response body')
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let eventName: string | null = null
  let dataLines: string[] = []

  const flush = () => {
    if (!eventName) return
    const dataStr = dataLines.join('\n')
    let data: any = {}
    try { data = dataStr ? JSON.parse(dataStr) : {} } catch { data = { raw: dataStr } }
    onEvent({ event: eventName, data } as SseEvent)
    eventName = null
    dataLines = []
  }

  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split(/\r?\n/)
    buffer = lines.pop() ?? ''
    for (const line of lines) {
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim()
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim())
      } else if (line === '') {
        flush()
      }
    }
  }
  // flush tail
  if (eventName) flush()
}
