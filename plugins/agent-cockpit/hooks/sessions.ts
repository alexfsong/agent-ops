// Pure helpers: reading the session tools' answers and arranging the cards.
import type { McpToolResult } from 'claude-code'

import type { Card, Numbers, Status } from '../types'

export const OPEN_URL = 'https://claude.ai/code/'
export const ORDER: readonly Status[] = ['needs-you', 'working', 'review', 'stopped', 'done']

const DAY = 86_400_000
/** How far back a session shows: done ones for 3 days (8 at most), the rest for 14. */
const DONE_DAYS = 3
const DONE_MAX = 8
const ACTIVE_DAYS = 14

type Obj = Record<string, unknown>
const obj = (v: unknown): Obj => (v !== null && typeof v === 'object' && !Array.isArray(v) ? (v as Obj) : {})
const str = (v: unknown): string => (typeof v === 'string' ? v : '')

/** Text on one line, cut to `max` characters. */
export function oneLine(s: string, max = 400): string {
  const t = s.replace(/\s+/g, ' ').trim()
  return t.length > max ? `${t.slice(0, max - 1)}…` : t
}

/** Every text block of a tool result, on one line. */
export function textOf(res: McpToolResult): string {
  return oneLine(res.content.map(b => (b.type === 'text' ? str(b.text) : '')).join(' '), 300)
}

/**
 * The rows of a list_sessions answer. The JSON comes as structured content, or
 * in a text block that may be wrapped in a notice, so this reads from the first
 * `{` to the last `}` of each block.
 */
export function parseList(res: McpToolResult): { rows: unknown[]; more: boolean } | undefined {
  const pick = (v: unknown): { rows: unknown[]; more: boolean } | undefined => {
    const o = obj(v)
    const ccr = obj(o.ccr)
    const rows = Array.isArray(ccr.data) ? ccr.data : Array.isArray(o.data) ? o.data : Array.isArray(o.sessions) ? o.sessions : undefined
    return rows ? { rows, more: ccr.has_more === true || o.has_more === true } : undefined
  }
  const structured = pick(res.structuredContent)
  if (structured) return structured
  for (const block of res.content) {
    const text = block.type === 'text' ? str(block.text) : ''
    const start = text.indexOf('{')
    const end = text.lastIndexOf('}')
    if (start < 0 || end <= start) continue
    try {
      const found = pick(JSON.parse(text.slice(start, end + 1)))
      if (found) return found
    } catch {
      // Not JSON: try the next block.
    }
  }
  return undefined
}

/** The session id in a get_session answer (its own record comes first). */
export function sessionIdIn(res: McpToolResult): string {
  return /"id"\s*:\s*"(session_[A-Za-z0-9]+)"/.exec(textOf(res))?.[1] ?? ''
}

/** list_sessions' status bucket and state, as the user reads them. */
export function statusOf(bucket: string, state: string): Status {
  if (bucket === 'BLOCKED') return 'needs-you'
  if (bucket === 'WORKING' || (!bucket && state === 'RUNNING')) return 'working'
  if (bucket === 'REVIEW_READY') return 'review'
  if (bucket === 'FAILED') return 'stopped'
  return 'done'
}

/** One list_sessions row as a card; none for an archived or malformed row. */
export function toCard(raw: unknown): Card | undefined {
  const r = obj(raw)
  const id = str(r.id)
  const state = str(r.session_status).replace('SESSION_STATUS_', '')
  if (!/^session_[A-Za-z0-9]+$/.test(id) || state === 'ARCHIVED') return undefined
  const summary = obj(r.post_turn_summary)
  const ask = oneLine(str(summary.needs_action))
  const detail = str(summary.status_detail)
  return {
    id,
    title: oneLine(str(r.title), 120) || 'Untitled session',
    status: statusOf(str(r.status_bucket).replace('SESSION_STATUS_BUCKET_', ''), state),
    updatedAt: str(r.updated_at),
    ask,
    task: oneLine(str(r.task_summary), 300),
    latest: oneLine(str(summary.recent_action) || (oneLine(detail) === ask ? '' : detail), 300),
    unread: r.unread === true,
    onComputer: r.environment_kind === 'bridge',
  }
}

/** Ms since the epoch for an ISO time; 0 when it does not parse. */
export const timeOf = (iso: string): number => Date.parse(iso) || 0

/** The cards to show: by status in ORDER, newest first, recent ones only. */
export function arrange(cards: Card[], now: number): Card[] {
  const recent = cards.filter(c => now - timeOf(c.updatedAt) <= (c.status === 'done' ? DONE_DAYS : ACTIVE_DAYS) * DAY)
  recent.sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status) || timeOf(b.updatedAt) - timeOf(a.updatedAt))
  let done = 0
  return recent.filter(c => c.status !== 'done' || ++done <= DONE_MAX)
}

/** Keeps each listed session's number and gives new ones the next; drops the rest. */
export function numberCards(numbers: Numbers, cards: Card[]): Numbers {
  const by: Record<string, number> = {}
  let next = numbers.next
  for (const c of cards) by[c.id] = numbers.by[c.id] ?? next++
  return { next, by }
}

/** "just now", "5m ago", "3h ago", "2d ago"; empty for no time. */
export function ago(then: number, now: number): string {
  if (!then) return ''
  const s = Math.max(0, Math.round((now - then) / 1000))
  if (s < 60) return 'just now'
  const m = Math.round(s / 60)
  if (m < 60) return `${m}m ago`
  const h = Math.round(m / 60)
  if (h < 48) return `${h}h ago`
  return `${Math.round(h / 24)}d ago`
}

/** "2 need you · 1 working · 3 done": the counts that are not zero. */
export function headline(cards: Card[]): string {
  const n = (s: Status) => cards.filter(c => c.status === s).length
  const parts: string[] = []
  if (n('needs-you')) parts.push(`${n('needs-you')} need${n('needs-you') === 1 ? 's' : ''} you`)
  if (n('working')) parts.push(`${n('working')} working`)
  if (n('review')) parts.push(`${n('review')} to review`)
  if (n('stopped')) parts.push(`${n('stopped')} stopped`)
  if (n('done')) parts.push(`${n('done')} done`)
  return parts.join(' · ')
}

/** `@3 yes, the 10M one` (or `@3: ...`): a reply typed in the chat, by card number. */
export function parseAt(text: string): { n: number; body: string } | undefined {
  const m = /^\s*@(\d{1,3})[\s:,]+([\s\S]*\S)\s*$/.exec(text)
  return m?.[1] && m[2] ? { n: Number(m[1]), body: m[2] } : undefined
}

/** The message a reply becomes, so the agent knows who is answering. */
export function framed(body: string): string {
  return `Reply from the user, typed into their agent cockpit:\n\n${body}`
}
