#!/usr/bin/env bash
# Mac setup for agent-ops. Idempotent: every step checks first, so re-running is safe.
#   ops/mac/setup.sh [--yes]
# Light: agents run in the cloud, GitHub is the board and ntfy pushes reach your phone, so nothing runs here.
# Steps (each asks first, unless --yes): 1 tools  2 GitHub sign-in  3 `ao` on your PATH  4 project clones
#   5 phone pushes (ntfy, sent by each repo's GitHub Actions)  6 turn off telemetry to the retired local dashboard
# Written for macOS's stock bash 3.2. AO_SETUP_ANY_OS=1 lets it run elsewhere (used by the tests).
set -euo pipefail
AO_HOME="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
YES=0
for arg in "$@"; do
  case "$arg" in
    --yes) YES=1 ;;
    --skip-docker) ;;  # Docker is gone; kept so old instructions still work
    -h|--help) sed -n '2,6p' "$0"; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

bold() { printf '\n\033[1m%s\033[0m\n' "$*"; }
ok()   { printf '  ✓ %s\n' "$*"; }
note() { printf '  · %s\n' "$*"; }
have() { command -v "$1" >/dev/null 2>&1; }
if [ "$YES" = 0 ] && ! { exec 3</dev/tty; } 2>/dev/null; then YES=1; note "no terminal: taking the defaults"; fi
ask() {  # ask "question" [y|n]: the default is what --yes answers
  local d="${2:-y}" r=""
  if [ "$YES" = 1 ]; then [ "$d" = y ]; return; fi
  if [ "$d" = y ]; then read -r -u 3 -p "  $1 [Y/n] " r || r=""; else read -r -u 3 -p "  $1 [y/N] " r || r=""; fi
  r="${r:-$d}"; [[ "$r" =~ ^[Yy] ]]
}
user_env() {  # user_env NAME: a value from the env block of ~/.claude/settings.json
  python3 - "$1" <<'PY'
import json, pathlib, sys
p = pathlib.Path.home() / ".claude" / "settings.json"
try:
    print(json.loads(p.read_text()).get("env", {}).get(sys.argv[1], ""))
except (OSError, ValueError):
    print("")
PY
}
set_user_env() {  # set_user_env NAME VALUE: merge into ~/.claude/settings.json (previous copy kept as .bak)
  python3 - "$1" "$2" <<'PY'
import json, pathlib, shutil, sys
p = pathlib.Path.home() / ".claude" / "settings.json"
cur = json.loads(p.read_text()) if p.exists() and p.read_text().strip() else {}
if p.exists():
    shutil.copy(p, str(p) + ".bak")
cur.setdefault("env", {})[sys.argv[1]] = sys.argv[2]
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text(json.dumps(cur, indent=2) + "\n")
PY
}

if [ "$(uname -s)" != "Darwin" ] && [ "${AO_SETUP_ANY_OS:-0}" != "1" ]; then
  echo "This script sets up a Mac. On a Linux server, follow docs/RUNBOOK.md instead." >&2
  exit 1
fi

bold "1/6  Tools"
have brew || { echo "  Install Homebrew first (https://brew.sh), then re-run this script." >&2; exit 1; }
for t in gh jq; do if have "$t"; then ok "$t"; else brew install "$t"; fi; done
if python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
  ok "python3 $(python3 -c 'import platform; print(platform.python_version())')"
else
  brew install python
fi
if have claude; then
  ok "claude $(claude --version 2>/dev/null | head -1)"
elif ask "Install Claude Code (Homebrew cask)?"; then
  brew install --cask claude-code || note "that failed: use the official installer: curl -fsSL https://claude.ai/install.sh | bash"
fi

bold "2/6  GitHub"
if gh auth status >/dev/null 2>&1; then
  ok "gh is signed in as $(gh api user --jq .login 2>/dev/null || echo '?')"
else
  gh auth login --hostname github.com --git-protocol https --web
fi
gh auth setup-git >/dev/null 2>&1 || true

bold "3/6  The ao command"
mkdir -p "$HOME/.local/bin"
ln -sfn "$AO_HOME/bin/ao" "$HOME/.local/bin/ao"
ok "~/.local/bin/ao → $AO_HOME/bin/ao"
python3 - <<'PY'
import pathlib, re
rc = pathlib.Path.home() / ".zshrc"
text = rc.read_text() if rc.exists() else ""
block = '# >>> agent-ops >>>\nexport PATH="$HOME/.local/bin:$PATH"\n# <<< agent-ops <<<\n'
if ">>> agent-ops >>>" in text:
    new = re.sub(r"# >>> agent-ops >>>.*?# <<< agent-ops <<<\n?", lambda m: block, text, flags=re.S)
else:
    new = text.rstrip("\n") + ("\n\n" if text else "") + block
if new != text:
    rc.write_text(new)
    print("  ✓ ~/.zshrc: ~/.local/bin added to PATH (open a new terminal to pick it up)")
else:
    print("  ✓ ~/.zshrc already has ~/.local/bin on PATH")
PY

bold "4/6  Project clones (next to agent-ops; used by ao sync and ao fleet --run)"
projects="$(python3 - "$AO_HOME" <<'PY'
import json, pathlib, sys
cfg = json.loads((pathlib.Path(sys.argv[1]) / "projects.json").read_text())
for p in cfg["projects"]:
    if p.get("status", "active") != "archived":
        print(p["name"], p["repo"], p.get("path", ""))
PY
)"
while read -r name repo path; do
  [ -n "$name" ] || continue
  dest="$(dirname "$AO_HOME")/$name"
  if { [ -n "$path" ] && [ -d "${path/#\~/$HOME}/.git" ]; } || [ -d "$dest/.git" ] || [ -d "$HOME/code/$name/.git" ]; then
    ok "$name"
  elif ask "Clone $repo into $dest?"; then
    gh repo clone "$repo" "$dest" -- --quiet && ok "$name → $dest"
  fi
done <<EOF
$projects
EOF

bold "5/6  Phone pushes (ntfy)"
NTFY_URL="$(user_env AGENT_NTFY_URL)"
if [ -n "$NTFY_URL" ]; then
  ok "AGENT_NTFY_URL is set: $NTFY_URL"
elif ask "Set up phone notifications through ntfy.sh (free, a private random topic)?"; then
  NTFY_URL="https://ntfy.sh/agent-ops-$(openssl rand -hex 12)"
  set_user_env AGENT_NTFY_URL "$NTFY_URL"
  ok "AGENT_NTFY_URL saved to ~/.claude/settings.json (Claude Code hooks and ao both read it there)"
fi
if [ -n "$NTFY_URL" ]; then
  note "On your phone: install the ntfy app, tap +, and subscribe to the topic '${NTFY_URL##*/}' on ${NTFY_URL%/*}"
  note "Anyone who knows the topic name can read it, so keep it private."
  if ask "Send a test notification?"; then
    curl -fsS -m 10 -H "Title: agent-ops" -H "Tags: robot" -d "Notifications from your agents will arrive here." "$NTFY_URL" >/dev/null \
      && ok "sent" || note "couldn't reach $NTFY_URL"
  fi
  if ask "Let each project's GitHub Actions send these pushes (stores the topic as the repo secret AGENT_NTFY_URL)?"; then
    "$AO_HOME/bin/ao" secrets || note "that failed: run 'ao secrets' again once gh is signed in"
  fi
fi

bold "6/6  Telemetry"
endpoint="$(user_env OTEL_EXPORTER_OTLP_ENDPOINT)"
if [ -n "$endpoint" ] && [[ "$endpoint" == *localhost* || "$endpoint" == *127.0.0.1* ]]; then
  note "Claude Code exports usage to $endpoint, the local dashboard agent-ops no longer runs"
  if ask "Turn that export off?"; then
    python3 - <<'PY'
import json, pathlib, shutil
p = pathlib.Path.home() / ".claude" / "settings.json"
cur = json.loads(p.read_text())
shutil.copy(p, str(p) + ".bak")
env = cur.get("env", {})
for k in [k for k in env if k.startswith("OTEL_") or k == "CLAUDE_CODE_ENABLE_TELEMETRY"]:
    del env[k]
p.write_text(json.dumps(cur, indent=2) + "\n")
PY
    ok "removed the telemetry settings from ~/.claude/settings.json (previous copy kept as .bak)"
  fi
else
  ok "${endpoint:-off (usage is on claude.ai → Settings → Usage)}"
fi

bold "Check"
"$AO_HOME/bin/ao" doctor || true
cat <<'EOF'

Next:
  · Phone: the Claude app (agents live in the Code tab), the GitHub app, and ntfy subscribed to your topic
  · Open a new terminal, then: ao cockpit          (what needs you, with links to each agent's session)
  · ao fleet                                      (what agents would start now; ao fleet --run starts them in the cloud)
  · From anywhere: open a session on agent-ops and type /fleet
  · ao routines                                   (scheduled workers and one-tap dispatch, set up at claude.ai/code)
  · docs/RUNBOOK.md                               (daily flow, adding a project, troubleshooting)
EOF
