#!/usr/bin/env bash
# Mac cockpit setup for agent-ops. Idempotent: every step checks first, so re-running is safe.
#   ops/mac/setup.sh [--yes] [--skip-docker]
# Steps (each asks first, unless --yes): 1 tools  2 GitHub sign-in  3 `ao` on your PATH  4 project clones
#   5 phone notifications (ntfy)  6 dashboard  7 Claude Code telemetry → dashboard  8 sandboxed runner (optional)
# Written for macOS's stock bash 3.2. AO_SETUP_ANY_OS=1 lets it run elsewhere (used by the tests).
set -euo pipefail
AO_HOME="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OBS_ENV="${AO_OBS_ENV:-$AO_HOME/ops/observability/.env}"
YES=0; SKIP_DOCKER=0
for arg in "$@"; do
  case "$arg" in
    --yes) YES=1 ;;
    --skip-docker) SKIP_DOCKER=1 ;;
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
keychain_set() {  # keychain_set NAME "hint": prompts for the value (never echoed, never in shell history)
  note "$2"
  security add-generic-password -U -s agent-ops -a "$1" -w && ok "saved $1 in the Keychain (service agent-ops)"
}

if [ "$(uname -s)" != "Darwin" ] && [ "${AO_SETUP_ANY_OS:-0}" != "1" ]; then
  echo "This script sets up a Mac. On a Linux server, follow docs/RUNBOOK.md instead." >&2
  exit 1
fi

bold "1/8  Tools"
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
if [ "$SKIP_DOCKER" = 1 ]; then
  note "Docker steps skipped (--skip-docker)"
elif have docker; then
  ok "docker"
elif ask "Install OrbStack (a light Docker for Mac, for the dashboard and the sandboxed runner)?"; then
  brew install --cask orbstack
  note "Open OrbStack once to finish its setup, then re-run this script for the Docker steps."
  SKIP_DOCKER=1
else
  SKIP_DOCKER=1
fi

bold "2/8  GitHub"
if gh auth status >/dev/null 2>&1; then
  ok "gh is signed in as $(gh api user --jq .login 2>/dev/null || echo '?')"
else
  gh auth login --hostname github.com --git-protocol https --web
fi
gh auth setup-git >/dev/null 2>&1 || true

bold "3/8  The ao command"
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

bold "4/8  Project clones (next to agent-ops)"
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

bold "5/8  Phone notifications (ntfy)"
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
fi

bold "6/8  Dashboard (Grafana, Prometheus, Loki, OpenTelemetry collector, GitHub bridge)"
if [ -f "$OBS_ENV" ]; then
  ok "$OBS_ENV exists"
else
  python3 - "$AO_HOME/ops/observability/.env.example" "$OBS_ENV" "$NTFY_URL" <<'PY'
import os, pathlib, secrets, sys
src, dst, ntfy = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3]
vals = {"GRAFANA_ADMIN_PASSWORD": secrets.token_urlsafe(18), "OTLP_TOKEN": secrets.token_hex(32), "NTFY_URL": ntfy}
out = []
for ln in src.read_text().splitlines():
    key = ln.split("=", 1)[0].strip()
    out.append(f"{key}={vals[key]}" if key in vals and not ln.lstrip().startswith("#") else ln)
fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as fh:
    fh.write("\n".join(out) + "\n")
PY
  ok "wrote $OBS_ENV (random Grafana password and collector token; readable only by you)"
fi
if [ "$SKIP_DOCKER" = 0 ] && ask "Start the dashboard now?"; then
  if ask "Store a read-only GitHub token for the dashboard in the Keychain? (otherwise it uses your gh login)" n; then
    keychain_set AGENT_DASHBOARD_GH_TOKEN "github.com/settings/personal-access-tokens → fine-grained, your agent repos, Contents + Issues + Pull requests: read-only. Paste it:"
  fi
  "$AO_HOME/bin/ao" dashboard up
fi

bold "7/8  Telemetry: Claude Code on this Mac → the dashboard"
if [ -n "$(user_env OTEL_EXPORTER_OTLP_ENDPOINT)" ]; then
  ok "already exporting to $(user_env OTEL_EXPORTER_OTLP_ENDPOINT)"
elif ask "Send Claude Code usage metrics from this Mac to the local dashboard?"; then
  "$AO_HOME/bin/ao" telemetry --target mac --apply
fi

bold "8/8  Sandboxed runner (optional: ao loop NAME --docker)"
if [ "$SKIP_DOCKER" = 1 ]; then
  note "skipped (needs Docker)"
elif ask "Build the runner image and store its two tokens in the Keychain?" n; then
  docker build -t agent-runner "$AO_HOME/ops/runner"
  keychain_set CLAUDE_CODE_OAUTH_TOKEN "Run 'claude setup-token' in another terminal (uses your subscription), then paste the token:"
  keychain_set AGENT_RUNNER_GH_TOKEN "Fine-grained token, only your agent repos: Contents, Issues, Pull requests read and write. Paste it:"
fi

bold "Check"
"$AO_HOME/bin/ao" doctor || true
cat <<'EOF'

Next:
  · Open a new terminal, then: ao cockpit          (what needs you, across every project)
  · ao dashboard open                             (Grafana: cockpit + Claude Code usage)
  · ao routines                                   (the scheduled cloud workers to create at claude.ai/code)
  · docs/RUNBOOK.md                               (daily flow, adding a project, troubleshooting)
EOF
