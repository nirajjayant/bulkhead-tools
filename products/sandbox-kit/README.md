# Agent Sandbox Starter Kit

A reference sandbox for running agent-generated code and tool calls. It applies the same controls boxcheck looks for.

| Control | Compose | Kubernetes |
|---|---|---|
| Unprivileged user, no sudo | `Dockerfile`, `user:` | `runAsNonRoot`, `runAsUser` |
| Read-only root filesystem, bounded scratch | `read_only`, `tmpfs` | `readOnlyRootFilesystem`, `emptyDir.sizeLimit` |
| No capabilities, no privilege escalation | `cap_drop: [ALL]`, `no-new-privileges` | `capabilities.drop`, `allowPrivilegeEscalation: false` |
| CPU, memory and process limits | `mem_limit`, `cpus`, `pids_limit` | `resources.limits`, `activeDeadlineSeconds` |
| No direct internet route | `internal: true` network | default-deny `NetworkPolicy` |
| Allowlisted egress only | Squid proxy, `proxy/allowlist.txt` | proxy `Deployment` + policy |
| No cluster credentials | n/a | `automountServiceAccountToken: false` |
| Kernel isolation for untrusted code | run under a sandboxed runtime | `runtimeClassName: gvisor` |

## Status

These configurations pass boxcheck at 96/100 (the two remaining low findings are base images pinned by tag rather than digest; pin digests for your architecture). The **Compose stack has been run end to end**: allowlisted egress works, other domains are refused and there is no route around the proxy. The **Kubernetes manifests have only been linted**, so verify them on your cluster before relying on them.

## Try it

```bash
docker compose up --build -d
```

```bash
docker compose exec sandbox python -c "import urllib.request as u; print(u.urlopen('https://pypi.org').status)"
```

Expect `200`: pypi.org is on the allowlist.

```bash
docker compose exec sandbox python -c "import urllib.request as u; u.urlopen('https://example.com')"
```

Expect a 403 tunnel error from the proxy.

```bash
docker compose exec sandbox python -c "import socket; socket.create_connection(('1.1.1.1', 443), timeout=3)"
```

Expect a network-unreachable error or timeout: there is no route that bypasses the proxy.

## Kubernetes

```bash
kubectl apply -f k8s/namespace.yaml -f k8s/networkpolicy.yaml -f k8s/egress-proxy.yaml -f k8s/sandbox-pod.yaml
```

Requirements: a CNI that enforces NetworkPolicy, a `gvisor` RuntimeClass (or change it to the sandboxed runtime you have), and the two images pushed to your registry in place of `registry.example.com/...`.

## What this does not cover

- Credentials the agent legitimately needs. Keep them outside the sandbox and have the proxy or a broker attach them, so the agent never holds a long-lived secret.
- DNS exfiltration. The Kubernetes policy allows cluster DNS; restrict or log it if that matters for your threat model.
- Hostile multi-tenant workloads. For those, use microVMs or a dedicated sandbox service and treat this kit as the inner layer.
