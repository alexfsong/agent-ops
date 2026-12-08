# Sandboxed agent runner: one queue item per container. The entrypoint starts as root only to install a
# default-deny egress firewall, then drops to the unprivileged `agent` user for good (no sudo, no
# capabilities, no_new_privs) and runs Claude Code with permission prompts skipped. That is safe only
# because of the sandbox: nothing the agent runs can loosen the firewall.
#   docker build -t agent-runner ops/runner
#   docker run --rm --cap-add=NET_ADMIN --cap-add=NET_RAW -e CLAUDE_CODE_OAUTH_TOKEN -e GH_TOKEN -e REPO=owner/name agent-runner
#   docker run --rm agent-runner --check                                               # tool versions
#   docker run --rm -it --cap-add=NET_ADMIN --cap-add=NET_RAW agent-runner --shell     # look around inside the sandbox
# `ao loop <project> --docker` does this for you, one container per item.
ARG NODE_IMAGE=node:22-bookworm-slim
FROM ${NODE_IMAGE} AS node

FROM ubuntu:24.04
ARG CLAUDE_CODE_VERSION=latest
RUN apt-get update && apt-get install -y --no-install-recommends \
      git ca-certificates curl jq ripgrep less procps python3 python3-venv gh \
      iptables ipset iproute2 aggregate \
    && rm -rf /var/lib/apt/lists/*
# Node from the official image (Ubuntu's own nodejs is too old for Claude Code).
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
 && if [ -d /usr/local/lib/node_modules/corepack ]; then ln -s ../lib/node_modules/corepack/dist/corepack.js /usr/local/bin/corepack; fi \
 && npm install -g @anthropic-ai/claude-code@${CLAUDE_CODE_VERSION} && npm cache clean --force
# uv, for Python projects that use it (stacks/python/setup falls back to venv + pip without it).
RUN python3 -m venv /opt/uv && /opt/uv/bin/pip install --no-cache-dir --quiet uv \
 && ln -s /opt/uv/bin/uv /opt/uv/bin/uvx /usr/local/bin/
RUN useradd -m -s /bin/bash agent
COPY --chmod=0755 init-firewall.sh run-task.sh /usr/local/bin/
WORKDIR /home/agent
ENV CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 DISABLE_AUTOUPDATER=1
ENTRYPOINT ["/usr/local/bin/run-task.sh"]
