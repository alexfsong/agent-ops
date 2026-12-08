# Runner

A container for unattended runs on your own machine. It works one queue item with permission prompts
skipped, which is safe only because of the sandbox:

- The entrypoint starts as root just long enough to install a default-deny egress firewall. It allows the
  GitHub ranges, the Anthropic API, npm, PyPI and `EXTRA_ALLOWED_HOSTS`, drops IPv6, and sends DNS only to
  the configured resolver. Then it drops to the `agent` user for good: no capabilities, `no_new_privs`, no sudo.
- The container refuses to start without the firewall, unless you set `SKIP_FIREWALL=1`.

```bash
docker build -t agent-runner ops/runner
ao loop <project> --docker --max 3      # tokens from env or the Keychain; joins the dashboard's network for telemetry
docker run --rm agent-runner --check     # tool versions
docker run --rm -it --cap-add=NET_ADMIN --cap-add=NET_RAW agent-runner --shell   # look around inside the sandbox
```
