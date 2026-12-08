// What the Agents pane keeps in $.state. Bump a shape tag in hooks/register.tsx
// when one of these changes, so a reload declines what older code stored.

/** Where a session stands, from the user's side. */
export type Status = 'needs-you' | 'working' | 'review' | 'stopped' | 'done'

/** One agent session as the pane draws it. */
export type Card = {
  id: string
  title: string
  status: Status
  /** ISO time of the session's last change. */
  updatedAt: string
  /** The session's open question to the user (needs_action). */
  ask: string
  /** What a running session is doing now (task_summary). */
  task: string
  /** What it did last (recent_action, or status_detail). */
  latest: string
  unread: boolean
  /** Runs on the user's computer (Remote Control) rather than in the cloud. */
  onComputer: boolean
}

/** The last check of the session list. Times are ms since the epoch. */
export type Fetched = { at: number; okAt: number; error: string; more: boolean }

/** The last reply sent to one session: `n` counts sends (it keys the reply box). */
export type Reply = { n: number; at: number; text: string; error: string }

/** Stable short numbers per session id, for `@n` replies typed in the chat. */
export type Numbers = { next: number; by: Record<string, number> }

declare module 'claude-code' {
  interface PluginState {
    'agent-cockpit': {
      cards: Shaped<Card[]>
      fetched: Shaped<Fetched>
      replies: Shaped<Record<string, Reply>>
      numbers: Shaped<Numbers>
      replyOpen: Shaped<Record<string, boolean>>
      showDone: boolean
      closed: boolean
    }
  }
}
