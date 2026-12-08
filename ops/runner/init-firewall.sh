#!/usr/bin/env bash
# Default-deny egress for the runner. Runs as root, before run-task.sh drops to the agent user.
# Allows: loopback, DNS to the configured resolvers, GitHub (its published ranges), the Anthropic API,
# npm, PyPI, and EXTRA_ALLOWED_HOSTS (space-separated: e.g. otel-collector, or your collector's public host).
# Everything else is rejected, IPv6 included. Adapted from Anthropic's reference devcontainer firewall.
# Test knobs (set by whoever starts the container, never by the agent): FIREWALL_SKIP_GITHUB_META=1,
# FIREWALL_VERIFY_ALLOWED=<url> and FIREWALL_VERIFY_BLOCKED=<url> (the self-check targets).
set -euo pipefail
HOSTS="api.anthropic.com statsig.anthropic.com registry.npmjs.org pypi.org files.pythonhosted.org
       github.com api.github.com codeload.github.com objects.githubusercontent.com raw.githubusercontent.com
       release-assets.githubusercontent.com ${EXTRA_ALLOWED_HOSTS:-}"
VERIFY_ALLOWED="${FIREWALL_VERIFY_ALLOWED:-https://api.github.com/zen}"
VERIFY_BLOCKED="${FIREWALL_VERIFY_BLOCKED:-https://example.com}"

iptables -F OUTPUT; iptables -F INPUT
ipset create allowed hash:net -exist
ipset flush allowed
if [ "${FIREWALL_SKIP_GITHUB_META:-0}" != "1" ]; then
  meta=$(curl -fsS --max-time 20 https://api.github.com/meta) || { echo "firewall: can't fetch GitHub's IP ranges" >&2; exit 1; }
  for cidr in $(jq -r '(.web + .api + .git)[]' <<<"$meta" | grep -v ':' | aggregate -q); do ipset add -exist allowed "$cidr"; done
fi
for h in $HOSTS; do
  ips=$(getent ahostsv4 "$h" | awk '{print $1}' | sort -u || true)   # getent also reads /etc/hosts (--add-host)
  if [ -z "$ips" ]; then echo "firewall: warning: can't resolve $h" >&2; continue; fi
  for ip in $ips; do ipset add -exist allowed "$ip"; done
done

iptables -A OUTPUT -o lo -j ACCEPT
iptables -A INPUT -i lo -j ACCEPT
for ns in $(awk '/^nameserver/ {print $2}' /etc/resolv.conf | grep -v ':'); do
  iptables -A OUTPUT -p udp -d "$ns" --dport 53 -j ACCEPT
  iptables -A OUTPUT -p tcp -d "$ns" --dport 53 -j ACCEPT
done
iptables -A INPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables -A OUTPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables -A OUTPUT -m set --match-set allowed dst -j ACCEPT
iptables -A OUTPUT -j REJECT --reject-with icmp-admin-prohibited   # fail fast rather than hang
iptables -P INPUT DROP; iptables -P FORWARD DROP; iptables -P OUTPUT DROP
if ip6tables -S >/dev/null 2>&1; then   # IPv6: loopback only
  ip6tables -F OUTPUT; ip6tables -F INPUT
  ip6tables -A OUTPUT -o lo -j ACCEPT; ip6tables -A INPUT -i lo -j ACCEPT
  ip6tables -P INPUT DROP; ip6tables -P FORWARD DROP; ip6tables -P OUTPUT DROP
fi

curl -fsS --max-time 10 -o /dev/null "$VERIFY_ALLOWED" || { echo "firewall: $VERIFY_ALLOWED should be reachable" >&2; exit 1; }
if curl -fsS --max-time 5 -o /dev/null "$VERIFY_BLOCKED" 2>/dev/null; then echo "firewall: $VERIFY_BLOCKED should be blocked" >&2; exit 1; fi
echo "firewall: up ($(ipset list allowed | grep -cE '^[0-9]') ranges allowed; checked $VERIFY_ALLOWED open, $VERIFY_BLOCKED blocked)"
