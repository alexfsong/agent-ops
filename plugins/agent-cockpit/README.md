# agent-cockpit

A live **Agents** pane for a Claude Code cloud session. It lists your agent sessions grouped by what they need
(Needs you, Working, Ready for review, Stopped, then Done folded away). It keeps itself current: while the pane is
on screen, it reads the session list every 20 seconds through the session tools, from code, without using any model
turns.

Each card shows the session's title, when it last changed, and either its question to you or what it is doing.
Below that are a reply box and an **Open session** link. A reply goes to that session as a message. You can also
type `@2 your answer` in the chat box. That answers card 2 the same way, without a model turn, which helps on a
phone whose app doesn't show the reply boxes.

## Open it

In a cloud session on agent-ops, type `/fleet cockpit`. Claude copies this folder into the session's mods folder.
The pane opens when that turn ends. After that, `/cockpit` reopens it in that session. Closing the pane keeps it
closed in that session until you type `/cockpit`.

A cloud session sleeps after a while with no activity. When it starts again, the mod isn't loaded by itself, even
though its files are still there. When you come back and the pane is gone, type `/fleet cockpit` again.

## What it can and can't do

- A reply reaches the agent as a message from the cockpit session, and the agent treats it as a peer's message.
  That's enough to answer a question or steer the work. It's not enough to approve a permission prompt or to
  authorize something the agent's rules hold back. For those, use **Open session** and answer there.
- It shows titles and summaries the other sessions wrote. It only shows them: no model reads them here.
- It relays only what you type, in a reply box or as `@n …` in the chat. A message another session sends this one
  is never relayed.

## Develop

```
claude plugin validate plugins/agent-cockpit
claude plugin test plugins/agent-cockpit
```

`hooks/register.tsx` holds the hooks and the pane. `hooks/sessions.ts` holds the pure helpers that read the session
tools' answers. `types/index.d.ts` declares what the pane keeps in `$.state`. When a stored value's shape changes,
bump its `shape` tag in `register.tsx`.
