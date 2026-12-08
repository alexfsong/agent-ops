#!/usr/bin/env bash
# Runner entrypoint. As root: default-deny firewall, then drop to the unprivileged `agent` user for good
# (no capabilities, no_new_privs, no sudo in the image), so nothing the agent runs can loosen the firewall.
# As agent: clone → setup → one /next-task run, with stream-json on stdout.
#   REPO=owner/name (required)  ITEM=<issue/PR number> (optional: else the top of the queue)
#   CLAUDE_CODE_OAUTH_TOKEN (from `claude setup-token`: uses your subscription)  GH_TOKEN (repo + PR access)
#   MAX_TURNS (default 150)  EXTRA_ALLOWED_HOSTS (e.g. otel-collector)  SKIP_FIREWALL=1 (debug only)
# Other modes: --check (tool versions)  --shell ['command'] (firewall + agent user, then a shell or the command)
set -euo pipefail
if [ "${1:-}" = "--check" ]; then
  echo "claude $(claude --version 2>/dev/null)"; gh --version | head -1; git --version; python3 --version
  echo "node $(node --version)"; echo "npm $(npm --version)"; uv --version
  exit 0
fi

if [ "$(id -u)" = "0" ]; then
  if [ "${SKIP_FIREWALL:-0}" = "1" ]; then echo "runner: firewall SKIPPED (SKIP_FIREWALL=1)" >&2
  else /usr/local/bin/init-firewall.sh >&2; fi
  export HOME=/home/agent USER=agent LOGNAME=agent AGENT_RUNNER_STAGE=agent
  cd /home/agent
  exec setpriv --reuid=agent --regid=agent --init-groups --inh-caps=-all --bounding-set=-all --no-new-privs -- "$0" "$@"
fi
if [ "${AGENT_RUNNER_STAGE:-}" != "agent" ] && [ "${SKIP_FIREWALL:-0}" != "1" ]; then
  echo "runner: start the container as root (the default) so the firewall goes up first, or set SKIP_FIREWALL=1" >&2
  exit 1
fi
if [ "${1:-}" = "--shell" ]; then
  shift
  if [ $# -gt 0 ]; then exec bash -c "$*"; else exec bash -l; fi
fi

: "${REPO:?set REPO=owner/name}"
: "${CLAUDE_CODE_OAUTH_TOKEN:?set CLAUDE_CODE_OAUTH_TOKEN (run: claude setup-token)}"
: "${GH_TOKEN:?set GH_TOKEN (fine-grained: contents + issues + pull requests, read/write, on the agent repos)}"
git config --global user.name "${GIT_AUTHOR_NAME:-agent-runner}"
git config --global user.email "${GIT_AUTHOR_EMAIL:-agent-runner@users.noreply.github.com}"
gh auth setup-git >&2
git clone --quiet --depth 50 "https://github.com/${REPO}.git" work >&2
cd work
if [ -x scripts/agent/setup ]; then scripts/agent/setup >&2; fi
export AGENT_SESSION_URL="${AGENT_SESSION_URL:-runner on $(hostname)}"
# Telemetry labels go in through --settings: settings env beats the process env and the repo's own settings.
settings=()
if [ -n "${OTEL_RESOURCE_ATTRIBUTES:-}" ]; then
  settings=(--settings "$(python3 -c 'import json, os; print(json.dumps({"env": {"OTEL_RESOURCE_ATTRIBUTES": os.environ["OTEL_RESOURCE_ATTRIBUTES"]}}))')")
fi
exec claude -p "/next-task ${ITEM:-}" "${settings[@]}" --permission-mode bypassPermissions \
  --output-format stream-json --verbose --max-turns "${MAX_TURNS:-150}"
