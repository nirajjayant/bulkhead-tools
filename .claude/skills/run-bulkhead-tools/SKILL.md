---
name: run-bulkhead-tools
description: Run, start, build, test, smoke-test or screenshot bulkhead-tools - the boxcheck CLI, the agent sandbox kit (Docker Compose) and the static website with its cost calculator.
---

Three things live here: the `boxcheck` CLI, a Docker Compose sandbox and a static site. Drive them with the two scripts in this directory. Paths are relative to the repo root.

## Prerequisites

Python 3.10+, Node 22, Docker with Compose, and the `playwright` npm package with Chromium. All were preinstalled in the Linux container this was verified in, so there is no install line here.

The Docker daemon may not be running in a container. Start it (as root):

```bash
(dockerd >/tmp/dockerd.log 2>&1 &); sleep 8; docker info >/dev/null && echo up
```

## Run (agent path)

CLI and unit tests (temp venv, no changes to the repo):

```bash
.claude/skills/run-bulkhead-tools/smoke.sh cli
```

Sandbox stack: builds, starts, checks allowlisted egress, blocked egress, no bypass route and hardening, then tears down:

```bash
.claude/skills/run-bulkhead-tools/smoke.sh kit
```

Website, desktop and mobile, with screenshots (open and look at them):

```bash
node .claude/skills/run-bulkhead-tools/driver.js /tmp/bulkhead-shots
```

## Run (human path)

```bash
python3 -m http.server 8000 --directory site
```

Open http://localhost:8000. Ctrl-C to stop.

## Gotchas

- **Proxy CA in image builds.** Behind a TLS-intercepting proxy, `docker compose up --build` fails at `apk add` with `certificate verify failed`, reported as `squid (no such package)`. `smoke.sh kit` works around it in a temporary copy: host network for the build plus the CA from `$PROXY_CA` (default `/root/.ccr/ca-bundle.crt`). Do not commit that into the product Dockerfiles.
- The sandbox image's default command exits at once; `smoke.sh` overrides it with `sleep` so there is something to `exec` into.
- The calculator's expected totals are hard-coded in `driver.js`. Update them if the default inputs in `site/calculator.html` change.
- `site/config.js` holds placeholders (name, bio, email). They render as-is until edited.

## Not covered

The Kubernetes manifests in `products/sandbox-kit/k8s` have been linted by boxcheck only, never applied to a cluster.
