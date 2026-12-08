// The Agents pane: every agent session, grouped by what it needs from you, kept
// live by polling the session tools from code (no model turns), with a reply box
// and an Open link on each card. `@n your reply` typed in the chat also answers.
import { atom, read, update } from 'claude-code'
import type { Color, EngineInterface, Register } from 'claude-code'

import type { Card, Status } from '../types'
import {
  OPEN_URL,
  ago,
  arrange,
  framed,
  headline,
  numberCards,
  oneLine,
  parseAt,
  parseList,
  sessionIdIn,
  textOf,
  timeOf,
  toCard,
} from './sessions'

const PANE = 'agent-cockpit'
const TITLE = 'Agents'
const SERVER = 'claude-code-remote'
const POLL_MS = 20_000
const LIST_LIMIT = 40
// Prompts the person typed (terminal, phone or web, the cloud host): never a
// peer session's message, a scheduled run or a plugin's prompt.
const PERSON = new Set(['composer', 'bridge', 'sdk'])

const LABEL: Record<Status, string> = {
  'needs-you': 'Needs you',
  working: 'Working',
  review: 'Ready for review',
  stopped: 'Stopped',
  done: 'Done',
}
const COLOR: Record<Status, Color> = {
  'needs-you': 'warning',
  working: 'suggestion',
  review: 'merged',
  stopped: 'error',
  done: 'success',
}

const cards = atom({ plugin: 'agent-cockpit', key: 'cards' } as const, [], { shape: 'cards-1' })
const fetched = atom({ plugin: 'agent-cockpit', key: 'fetched' } as const, { at: 0, okAt: 0, error: '', more: false }, { shape: 'fetched-1' })
const replies = atom({ plugin: 'agent-cockpit', key: 'replies' } as const, {}, { shape: 'replies-1' })
const numbers = atom({ plugin: 'agent-cockpit', key: 'numbers' } as const, { next: 1, by: {} }, { shape: 'numbers-1' })
const replyOpen = atom({ plugin: 'agent-cockpit', key: 'replyOpen' } as const, {}, { shape: 'reply-open-1' })
const showDone = atom({ plugin: 'agent-cockpit', key: 'showDone' } as const, false)
const closed = atom({ plugin: 'agent-cockpit', key: 'closed' } as const, false)

// Per load: who this session is, whether a check is running, and which
// sessions already needed the person at the last check (for the toast).
let selfId = ''
let checking = false
let asking: Set<string> | undefined

const errText = (err: unknown): string => oneLine(err instanceof Error ? err.message : String(err), 200)

async function whoAmI($: EngineInterface): Promise<string> {
  if (selfId) return selfId
  const cse = (await $.env.get('CLAUDE_CODE_REMOTE_SESSION_ID')) ?? ''
  if (/^cse_[A-Za-z0-9]+$/.test(cse)) selfId = `session_${cse.slice(4)}`
  if (!selfId) {
    try {
      selfId = sessionIdIn(await $.mcp.call(SERVER, 'get_session', {}))
    } catch {
      // Not a cloud session, or the tools are not up yet: leave nobody out.
    }
  }
  return selfId
}

async function isShowing($: EngineInterface): Promise<boolean> {
  return (await $.ui.panes()).some(p => p.id === PANE && p.isPlaced)
}

/** Reads the session list into the cards; skipped while nobody sees the pane. */
async function check($: EngineInterface, force = false): Promise<void> {
  if (checking || (!force && !(await isShowing($)))) return
  checking = true
  try {
    const me = await whoAmI($)
    const res = await $.mcp.call(SERVER, 'list_sessions', { limit: LIST_LIMIT, mine: true })
    const now = await $.clock.now()
    if (res.isError) throw new Error(textOf(res) || 'the session list answered with an error')
    const listed = parseList(res)
    if (!listed) throw new Error('the session list came back in a shape this pane does not read')
    const list = arrange(
      listed.rows.map(toCard).filter((c): c is Card => c !== undefined && c.id !== me),
      now,
    )
    await update($, cards, () => list)
    await update($, numbers, nums => numberCards(nums, list))
    await update($, fetched, () => ({ at: now, okAt: now, error: '', more: listed.more }))
    announce($, list)
  } catch (err) {
    const now = await $.clock.now()
    await update($, fetched, f => ({ ...f, at: now, error: errText(err) }))
  } finally {
    checking = false
  }
}

/** A toast when a session starts needing the person, and the status line. */
function announce($: EngineInterface, list: Card[]): void {
  const now = new Set(list.filter(c => c.status === 'needs-you').map(c => c.id))
  if (asking) {
    const fresh = list.filter(c => now.has(c.id) && !asking?.has(c.id))
    const first = fresh[0]
    if (fresh.length === 1 && first) $.ui.toast(`${first.title} needs you`)
    else if (fresh.length > 1) $.ui.toast(`${fresh.length} agents need you`)
  }
  asking = now
  $.ui.status(headline(list) ? `Agents: ${headline(list)}` : undefined)
}

/** Sends the person's words to a session; answers what to tell them. */
async function reply($: EngineInterface, card: Card, text: string): Promise<string> {
  const body = text.trim()
  if (!body) return 'Nothing to send.'
  try {
    const res = await $.mcp.call(SERVER, 'send_message', { session_id: card.id, message: framed(body) })
    if (res.isError) throw new Error(textOf(res) || 'the message was refused')
    const at = await $.clock.now()
    await update($, replies, r => ({ ...r, [card.id]: { n: (r[card.id]?.n ?? 0) + 1, at, text: oneLine(body, 160), error: '' } }))
    $.clock.after(5_000, () => void check($))
    return `Sent to ${card.title}.`
  } catch (err) {
    const error = errText(err)
    await update($, replies, r => {
      const last = r[card.id]
      return { ...r, [card.id]: { n: last?.n ?? 0, at: last?.at ?? 0, text: last?.text ?? '', error } }
    })
    return `Not sent to ${card.title}: ${error}`
  }
}

async function openPane($: EngineInterface, asked: boolean): Promise<void> {
  if (asked) await update($, closed, () => false, { lasts: 'transcript' })
  await $.ui.open({ id: PANE, title: TITLE })
  void check($, true)
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'cockpit',
      description: 'Open the Agents pane: your sessions, live, with a reply box and a link on each',
    })
    if (!(await read($, closed))) void openPane($, false)
    $.clock.every(POLL_MS, () => void check($))

    return next(e)
  })

  // Someone opened this session in an app: bring the pane up to date.
  on('session.attach', async ($, e, next) => {
    const attached = await next(e)
    $.clock.after(1_500, () => void check($))

    return attached
  })

  on('command.run', { command: 'cockpit' }, async $ => {
    await openPane($, true)

    return { text: 'Agents pane open. It checks your sessions every 20 seconds while it is on screen.' }
  })

  // Closed by hand: stay closed in this session (across restarts) until /cockpit.
  on('ui.close', async ($, e, next) => {
    if (e.id === PANE && e.origin.kind === 'person') await update($, closed, () => true, { lasts: 'transcript' })

    return next(e)
  })

  // `@n your reply` in the chat answers card n without a model turn.
  on('prompt.submit', async ($, e, next) => {
    const asked = parseAt(e.text)
    if (!asked || e.command || e.isMeta || !PERSON.has(e.origin.kind)) return next(e)
    const nums = await read($, numbers)
    if (Object.keys(nums.by).length === 0) return next(e)
    const id = Object.keys(nums.by).find(k => nums.by[k] === asked.n)
    const card = (await read($, cards)).find(c => c.id === id)
    if (!card) return { drop: `No agent is numbered @${asked.n} in the Agents pane right now.` }

    return { drop: await reply($, card, asked.body) }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Button, Input, Link } = $.ui.resolve(e)
    const list = await read($, cards)
    const last = await read($, fetched)
    const nums = await read($, numbers)
    const sent = await read($, replies)
    const open = await read($, replyOpen)
    const doneShown = await read($, showDone)
    const now = await $.clock.now()
    const of = (s: Status) => list.filter(c => c.status === s)
    const label = (c: Card) => `@${nums.by[c.id] ?? '?'}`

    if (e.props.placement === 'widget') {
      return (
        <Box flexDirection="column">
          <Text bold>{headline(list) || 'No agents lately'}</Text>
          {of('needs-you')
            .slice(0, 3)
            .map(c => (
              <Text wrap="truncate-end">
                {label(c)} {c.title}
              </Text>
            ))}
        </Box>
      )
    }

    const card = (c: Card) => {
      const r = sent[c.id]
      const replied = r && r.at > timeOf(c.updatedAt) ? r : undefined
      const canReply = c.status !== 'done' || open[c.id] === true
      const where = [ago(timeOf(c.updatedAt), now), c.onComputer ? 'on your computer' : '', c.unread ? 'unread' : '']
        .filter(Boolean)
        .join(' · ')

      return (
        <Box key={`card-${c.id}`} flexDirection="column" marginTop={1}>
          <Text wrap="truncate-end">
            <Text bold color={COLOR[c.status]}>
              {label(c)}
            </Text>{' '}
            <Text bold>{c.title}</Text>
            <Text dimColor>{where ? `  ${where}` : ''}</Text>
          </Text>
          {c.ask ? <Text>Asks: {c.ask}</Text> : null}
          {c.task ? (
            <Text dimColor maxLines={2}>
              {c.task}
            </Text>
          ) : null}
          {c.latest && !c.ask ? (
            <Text dimColor maxLines={2}>
              {c.latest}
            </Text>
          ) : null}
          {r?.error ? <Text color="error">Not sent: {r.error}</Text> : null}
          {replied && !r?.error ? (
            <Text dimColor wrap="truncate-end">
              You replied {ago(replied.at, now)}: {replied.text}
            </Text>
          ) : null}
          {canReply ? (
            <Input
              key={`reply-${c.id}-${r?.n ?? 0}`}
              placeholder={c.ask ? 'Answer…' : 'Message this agent…'}
              submitLabel="send"
              onSubmit={value => {
                void reply($, c, value).then(said => $.ui.toast(said))
              }}
            />
          ) : null}
          <Box flexDirection="row" gap={2}>
            <Link href={OPEN_URL + c.id} label="Open session" />
            {canReply ? null : (
              <Button
                key={`reply-open-${c.id}`}
                label="Reply"
                plain
                dimColor
                onPress={() => {
                  void update($, replyOpen, o => ({ ...o, [c.id]: true }))
                }}
              />
            )}
          </Box>
        </Box>
      )
    }

    const groups = (['needs-you', 'working', 'review', 'stopped'] as const).filter(s => of(s).length > 0)
    const done = of('done')

    return (
      <Box flexDirection="column">
        <Box flexDirection="row" justifyContent="space-between">
          <Text bold>{headline(list) || (last.at ? 'No agent sessions lately' : 'Reading your sessions…')}</Text>
          <Button
            key="refresh"
            label="Refresh"
            plain
            dimColor
            onPress={() => {
              void check($, true)
            }}
          />
        </Box>
        {last.error ? (
          <Text color="error">
            Can't read the session list: {last.error}. Trying again every 20 s
            {last.okAt ? `; last good check ${ago(last.okAt, now)}` : ''}.
          </Text>
        ) : null}
        {groups.map(s => (
          <Box key={`group-${s}`} flexDirection="column" marginTop={1}>
            <Text bold color={COLOR[s]}>
              {LABEL[s]} · {of(s).length}
            </Text>
            {of(s).map(card)}
          </Box>
        ))}
        {done.length > 0 ? (
          <Box key="group-done" flexDirection="column" marginTop={1}>
            <Button
              key="toggle-done"
              label={`${doneShown ? 'Hide' : 'Show'} done · ${done.length}`}
              plain
              onPress={() => {
                void update($, showDone, v => !v)
              }}
            />
            {doneShown ? done.map(card) : null}
          </Box>
        ) : null}
        <Box flexDirection="column" marginTop={1}>
          <Text dimColor>Live: checks every 20 s while this pane is on screen{last.more ? ' (your newest 40 sessions)' : ''}.</Text>
          <Text dimColor>Answer in a card, or type @2 your answer in the chat.</Text>
        </Box>
      </Box>
    )
  })
}
