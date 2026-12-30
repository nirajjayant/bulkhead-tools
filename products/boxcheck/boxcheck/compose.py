"""Docker Compose checks."""
from __future__ import annotations

from .model import Finding, looks_like_inline_secret

DANGEROUS_CAPS = {"ALL", "SYS_ADMIN", "SYS_PTRACE", "SYS_MODULE", "NET_ADMIN", "NET_RAW", "DAC_READ_SEARCH", "SYS_RAWIO", "BPF"}
SENSITIVE_HOST_PATHS = ("/", "/etc", "/proc", "/sys", "/dev", "/var/run", "/run", "/root", "/home", "/var/lib/docker")
IGNORE_LABEL = "boxcheck.ignore"


def _as_list(value) -> list:
    if value is None:
        return []
    if isinstance(value, dict):
        return [f"{k}={v}" if v is not None else str(k) for k, v in value.items()]
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]


def _labels(service: dict) -> dict:
    labels = service.get("labels") or {}
    if isinstance(labels, list):
        out = {}
        for item in labels:
            key, _, val = str(item).partition("=")
            out[key] = val
        return out
    return {str(k): str(v) for k, v in labels.items()}


def _ignored(service: dict) -> set[str]:
    raw = _labels(service).get(IGNORE_LABEL, "")
    return {r.strip().upper() for r in raw.split(",") if r.strip()}


def _volume_sources(service: dict) -> list[str]:
    sources = []
    for vol in service.get("volumes") or []:
        if isinstance(vol, dict):
            if vol.get("type", "bind") == "bind" and vol.get("source"):
                sources.append(str(vol["source"]))
        else:
            parts = str(vol).split(":")
            if len(parts) >= 2:
                sources.append(parts[0])
    return sources


def _env_items(service: dict) -> list[tuple[str, object]]:
    env = service.get("environment")
    if isinstance(env, dict):
        return list(env.items())
    items = []
    for entry in env or []:
        name, sep, value = str(entry).partition("=")
        items.append((name, value if sep else None))
    return items


def _has_limits(service: dict) -> tuple[bool, bool, bool]:
    limits = ((service.get("deploy") or {}).get("resources") or {}).get("limits") or {}
    mem = bool(service.get("mem_limit") or limits.get("memory"))
    cpu = bool(service.get("cpus") or limits.get("cpus"))
    pids = bool(service.get("pids_limit") or limits.get("pids"))
    return mem, cpu, pids


def _service_networks(service: dict) -> list[str]:
    nets = service.get("networks")
    if nets is None:
        return ["default"]
    if isinstance(nets, dict):
        return list(nets.keys())
    return [str(n) for n in nets]


def check_compose(path: str, doc: dict) -> list[Finding]:
    findings: list[Finding] = []
    networks = doc.get("networks") or {}

    def internal(name: str) -> bool:
        return bool((networks.get(name) or {}).get("internal"))

    for name, service in (doc.get("services") or {}).items():
        if not isinstance(service, dict):
            continue
        skip = _ignored(service)

        def add(rule: str, severity: str, title: str, fix: str) -> None:
            if rule not in skip:
                findings.append(Finding(rule, severity, title, path, name, fix))

        if service.get("privileged") is True:
            add("CP001", "critical", "Container runs privileged",
                "Remove 'privileged: true'. Grant the single capability you need, if any.")

        sources = _volume_sources(service)
        if any(s.rstrip("/").endswith("docker.sock") for s in sources):
            add("CP002", "critical", "Docker socket is mounted into the container",
                "Never mount docker.sock into an agent sandbox; it is root on the host.")
        for src in sources:
            clean = src.rstrip("/") or "/"
            if clean.endswith("docker.sock"):
                continue
            if clean in SENSITIVE_HOST_PATHS or clean.startswith("~") or "/.ssh" in clean or "/.aws" in clean:
                add("CP009", "high", f"Sensitive host path '{src}' is bind-mounted",
                    "Mount only a dedicated workspace directory, read-only where possible.")

        if service.get("network_mode") == "host":
            add("CP003", "high", "Container shares the host network namespace",
                "Use a user-defined network; put egress behind an allowlisting proxy.")
        if service.get("pid") == "host":
            add("CP003", "high", "Container shares the host PID namespace", "Remove 'pid: host'.")

        cap_add = {str(c).upper().removeprefix("CAP_") for c in _as_list(service.get("cap_add"))}
        bad = sorted(cap_add & DANGEROUS_CAPS)
        if bad:
            add("CP004", "high", f"Dangerous capabilities added: {', '.join(bad)}",
                "Drop these capabilities; they enable container escape or network tampering.")
        cap_drop = {str(c).upper() for c in _as_list(service.get("cap_drop"))}
        if "ALL" not in cap_drop:
            add("CP005", "medium", "Capabilities are not dropped (missing cap_drop: [ALL])",
                "Add 'cap_drop: [ALL]' and add back only what is strictly required.")

        sec_opts = [str(o).replace("=", ":").lower() for o in _as_list(service.get("security_opt"))]
        if any(o in ("seccomp:unconfined", "apparmor:unconfined") for o in sec_opts):
            add("CP011", "high", "seccomp or AppArmor is disabled (unconfined)",
                "Remove the unconfined option and keep the runtime default profile or a stricter one.")
        if not any(o in ("no-new-privileges:true", "no-new-privileges") for o in sec_opts):
            add("CP006", "medium", "no-new-privileges is not set",
                "Add 'security_opt: [no-new-privileges:true]' to block setuid escalation.")

        if service.get("read_only") is not True:
            add("CP007", "medium", "Root filesystem is writable",
                "Set 'read_only: true' and use tmpfs or a scoped volume for scratch space.")

        mem, cpu, pids = _has_limits(service)
        missing = [label for ok, label in ((mem, "memory"), (cpu, "cpu"), (pids, "pids")) if not ok]
        if missing:
            add("CP008", "medium", f"No resource limits for: {', '.join(missing)}",
                "Set mem_limit, cpus and pids_limit so a runaway agent cannot starve the host.")

        user = service.get("user")
        if user is None:
            add("CP010", "medium", "No 'user' set; container user is whatever the image defaults to",
                "Set 'user: \"10001:10001\"' (or another unprivileged UID) explicitly.")
        elif str(user).split(":")[0] in ("root", "0"):
            add("CP010", "high", "Container explicitly runs as root",
                "Run as an unprivileged numeric UID.")

        mode = service.get("network_mode")
        if mode not in ("none", "host") and not str(mode or "").startswith(("service:", "container:")):
            open_nets = [n for n in _service_networks(service) if not internal(n)]
            if open_nets:
                add("CP012", "medium",
                    f"Unrestricted egress: attached to non-internal network(s) {', '.join(open_nets)}",
                    "Attach the sandbox only to an 'internal: true' network and route egress through an allowlisting proxy.")

        for env_name, value in _env_items(service):
            if looks_like_inline_secret(str(env_name), value):
                add("CP013", "high", f"Secret-looking literal in environment: {env_name}",
                    "Use compose secrets or a credential broker; an agent can read its own environment.")
    return findings
