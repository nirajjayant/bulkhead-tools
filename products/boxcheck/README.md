# boxcheck

A containment linter for AI agent sandboxes. Point it at Dockerfiles, Compose files and Kubernetes manifests; it reports what would let an agent escape, exfiltrate data or exhaust the host, with a fix for each finding and a score out of 100.

```bash
pip install -e .
boxcheck ./deploy
```

```
[CRITICAL] CP002  Docker socket is mounted into the container
            at  deploy/compose.yaml (agent)
            fix Never mount docker.sock into an agent sandbox; it is root on the host.
...
Containment score: 0/100 (grade F)  |  3 critical, 6 high, 5 medium
```

## Options

| Flag | Meaning |
|---|---|
| `--format text\|json\|markdown` | Output format (default `text`) |
| `--fail-on low\|medium\|high\|critical` | Exit 1 when a finding at or above this level exists (default `high`) |

Exit codes: `0` clean at the chosen threshold, `1` findings, `2` path not found.

## What it checks

| Area | Rules |
|---|---|
| Dockerfile (`DF`) | Runs as root, unpinned base image, secrets in `ENV`/`ARG`, `curl \| sh`, sudo installed, remote `ADD` |
| Compose (`CP`) | Privileged, Docker socket, host network/PID, dangerous capabilities, missing `cap_drop: [ALL]`, no `no-new-privileges`, writable root filesystem, no memory/CPU/PID limits, sensitive host mounts, root user, unconfined seccomp/AppArmor, unrestricted egress, inline secrets |
| Kubernetes (`K`) | Privileged, host namespaces, `runAsNonRoot`, privilege escalation, capabilities, read-only root filesystem, resource limits, `hostPath`, seccomp profile, auto-mounted service account token, no sandboxed `runtimeClassName`, no egress NetworkPolicy, inline secrets |

Scoring starts at 100 and subtracts 30 per critical, 15 per high, 7 per medium and 2 per low finding. A is 90+, B 75+, C 60+, D 40+.

## Suppressing a rule

When a finding is intentional (an egress proxy has to reach the internet), suppress it on that workload and nowhere else:

- Compose: label `boxcheck.ignore: "CP012"`
- Kubernetes: annotation `boxcheck/ignore: "K011"`

## CI

```yaml
- run: pip install ./products/boxcheck && boxcheck ./deploy --fail-on high
```

## Limits

boxcheck reads static configuration. It does not inspect running containers, render Helm or Kustomize templates (render first, then scan the output), or evaluate cloud IAM. A good score means the common mistakes are absent; it is not a security certification.

## Development

```bash
pip install -e ".[dev]" && pytest
```
