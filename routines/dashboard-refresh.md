Refresh the Agent sessions dashboard, then stop.

Follow the `refresh` part of the fleet skill in this repo (`.claude/skills/fleet/SKILL.md`). Its dashboard is the one
`projects.json` names under `dashboard`. Do nothing else: start, message or archive no sessions, and change nothing on
GitHub or in any repository.

If this session lacks the session tools (`list_sessions`, `get_session`) or the artifact tools (`upload_asset`, `db_get`,
`db_write`), say which ones in one line and stop.
