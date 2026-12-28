export type ThreadStatus = 'idle' | 'running' | 'awaiting_approval' | 'flagged'

export type Role = 'user' | 'assistant'

export interface ChatMessage {
  id: string
  role: Role
  text: string
  time?: string
}

export interface PendingApproval {
  approval_id: string
  tool: string
  order_id?: string
  sku?: string
  amount?: number | null
  reason?: string
  args?: Record<string, unknown>
}

export interface ThreadSummary {
  thread_id: string
  title: string
  status: ThreadStatus
  flagged: boolean
  flag_ticket_id?: string | null
  pending_approval?: PendingApproval | null
  updated_at?: number
}

export interface ThreadDetail extends ThreadSummary {
  messages: ChatMessage[]
}

export interface ToolTraceItem {
  id: string
  tool: string
  state: 'running' | 'ok' | 'error'
  ms?: number
  args?: unknown
  result?: unknown
}

export interface AuditEntry {
  time?: string
  level?: string
  event: string
  thread_id?: string
  tool?: string
  ok?: boolean
  ms?: number
  decision?: string
  reason?: string
  rule?: string
  [k: string]: unknown
}

export interface OrderItem {
  sku: string
  name: string
  category: string
  qty: number
  price: number
  line_total: number
}

export interface Order {
  order_id: string
  customer_name: string
  phone: string
  area: string
  note: string
  status: string
  placed_on: string
  delivered_on: string | null
  items: OrderItem[]
  delivery_fee: number
  total: number
}

export interface Product {
  sku: string
  name: string
  category: string
  price: number
  in_stock: boolean
}

export interface ApprovalDecision {
  decision: 'approve' | 'reject'
  reason: string
  staff_name: string
}

export type SseEvent =
  | { event: 'run_started'; data: { thread_id: string } }
  | { event: 'user_message'; data: { thread_id: string; text: string } }
  | { event: 'tool_started'; data: { thread_id: string; tool: string; args?: unknown } }
  | { event: 'tool_finished'; data: { thread_id: string; tool: string; args?: unknown; result?: unknown; ms?: number; ok: boolean } }
  | { event: 'approval_required'; data: { thread_id: string; approval_id: string; tool: string; order_id?: string; sku?: string; amount?: number; reason?: string; args?: unknown } }
  | { event: 'guardrail_blocked'; data: { thread_id: string; kind: string } }
  | { event: 'chat_flagged'; data: { thread_id: string; ticket_id?: string } }
  | { event: 'assistant_message'; data: { thread_id: string; text: string } }
  | { event: 'error'; data: { thread_id: string; code: string; message: string; retryable?: boolean } }
  | { event: 'run_finished'; data: { thread_id: string; status: ThreadStatus } }

export const DEMO_STAFF_NAME = 'Aisha (Demo staff)'

export function formatRs(amount: number): string {
  return `Rs ${amount.toLocaleString('en-PK')}`
}

export function shortId(id: string): string {
  return id.slice(0, 8).replace(/-+$/, '')
}
