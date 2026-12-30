"""Kubernetes manifest checks."""
from __future__ import annotations

from .compose import DANGEROUS_CAPS
from .model import Finding, looks_like_inline_secret

WORKLOAD_KINDS = {"Pod", "Deployment", "StatefulSet", "DaemonSet", "ReplicaSet", "Job", "CronJob"}
IGNORE_ANNOTATION = "boxcheck/ignore"


def pod_spec(doc: dict) -> dict | None:
    kind = doc.get("kind")
    spec = doc.get("spec") or {}
    if kind == "Pod":
        return spec
    if kind == "CronJob":
        return ((((spec.get("jobTemplate") or {}).get("spec") or {}).get("template") or {}).get("spec"))
    if kind in WORKLOAD_KINDS:
        return (spec.get("template") or {}).get("spec")
    return None


def _ignored(doc: dict) -> set[str]:
    raw = ((doc.get("metadata") or {}).get("annotations") or {}).get(IGNORE_ANNOTATION, "")
    return {r.strip().upper() for r in str(raw).split(",") if r.strip()}


def check_workload(path: str, doc: dict) -> list[Finding]:
    spec = pod_spec(doc)
    if not isinstance(spec, dict):
        return []
    findings: list[Finding] = []
    skip = _ignored(doc)
    workload = f"{doc.get('kind')}/{(doc.get('metadata') or {}).get('name', '?')}"

    def add(rule: str, severity: str, title: str, fix: str, target: str = workload) -> None:
        if rule not in skip:
            findings.append(Finding(rule, severity, title, path, target, fix))

    for flag in ("hostNetwork", "hostPID", "hostIPC"):
        if spec.get(flag) is True:
            add("K002", "high", f"{flag} is enabled", f"Remove '{flag}: true'.")

    for vol in spec.get("volumes") or []:
        host_path = (vol.get("hostPath") or {}).get("path")
        if host_path is None:
            continue
        if str(host_path).rstrip("/").endswith("docker.sock") or "containerd.sock" in str(host_path):
            add("K008", "critical", f"Container runtime socket mounted via hostPath ({host_path})",
                "Remove it. Access to the runtime socket is root on the node.")
        else:
            add("K008", "high", f"hostPath volume mounted ({host_path})",
                "Use emptyDir or a PVC scoped to the sandbox instead of node filesystem paths.")

    if spec.get("automountServiceAccountToken") is not False:
        add("K010", "medium", "Service account token is auto-mounted",
            "Set 'automountServiceAccountToken: false' so the agent cannot call the Kubernetes API.")

    if not spec.get("runtimeClassName"):
        add("K011", "low", "No runtimeClassName; workload shares the node kernel via the default runtime",
            "For untrusted or model-generated code, use a sandboxed runtime class (gVisor, Kata).")

    pod_sc = spec.get("securityContext") or {}
    containers = [(c, False) for c in spec.get("containers") or []]
    containers += [(c, True) for c in spec.get("initContainers") or []]

    for container, is_init in containers:
        sc = container.get("securityContext") or {}
        target = f"{workload}:{container.get('name', '?')}"

        if sc.get("privileged") is True:
            add("K001", "critical", "Container runs privileged", "Remove 'privileged: true'.", target)

        non_root = sc.get("runAsNonRoot", pod_sc.get("runAsNonRoot"))
        run_as = sc.get("runAsUser", pod_sc.get("runAsUser"))
        if run_as == 0:
            add("K003", "high", "Container runs as UID 0", "Set runAsUser to an unprivileged UID.", target)
        elif non_root is not True and not (isinstance(run_as, int) and run_as > 0):
            add("K003", "high", "runAsNonRoot is not enforced",
                "Set 'runAsNonRoot: true' and a numeric runAsUser.", target)

        if sc.get("allowPrivilegeEscalation") is not False:
            add("K004", "medium", "allowPrivilegeEscalation is not false",
                "Set 'allowPrivilegeEscalation: false'.", target)

        caps = sc.get("capabilities") or {}
        if "ALL" not in {str(c).upper() for c in caps.get("drop") or []}:
            add("K005", "medium", "Capabilities are not dropped", "Set 'capabilities: {drop: [ALL]}'.", target)
        bad = sorted({str(c).upper().removeprefix("CAP_") for c in caps.get("add") or []} & DANGEROUS_CAPS)
        if bad:
            add("K005", "high", f"Dangerous capabilities added: {', '.join(bad)}",
                "Remove these capabilities.", target)

        if sc.get("readOnlyRootFilesystem") is not True:
            add("K006", "medium", "Root filesystem is writable",
                "Set 'readOnlyRootFilesystem: true' and mount emptyDir for scratch space.", target)

        seccomp = (sc.get("seccompProfile") or pod_sc.get("seccompProfile") or {}).get("type")
        if seccomp not in ("RuntimeDefault", "Localhost"):
            add("K009", "medium", "No seccomp profile (or Unconfined)",
                "Set 'seccompProfile: {type: RuntimeDefault}'.", target)

        if not is_init:
            limits = (container.get("resources") or {}).get("limits") or {}
            missing = [k for k in ("cpu", "memory") if k not in limits]
            if missing:
                add("K007", "medium", f"No resource limits for: {', '.join(missing)}",
                    "Set resources.limits so a runaway agent cannot starve the node.", target)

        for env in container.get("env") or []:
            if "value" in env and looks_like_inline_secret(str(env.get("name", "")), env.get("value")):
                add("K013", "high", f"Secret-looking literal in env: {env.get('name')}",
                    "Reference a Secret or, better, broker credentials outside the sandbox.", target)
    return findings


def _restricts_egress(policy: dict) -> bool:
    spec = policy.get("spec") or {}
    types = spec.get("policyTypes") or []
    return "Egress" in types


def check_network_policies(docs: list[tuple[str, dict]]) -> list[Finding]:
    """Set-level check: every namespace with a workload needs an egress-restricting NetworkPolicy."""
    covered: set[str] = set()
    for _, doc in docs:
        if doc.get("kind") in ("NetworkPolicy", "CiliumNetworkPolicy") and (
            doc.get("kind") == "CiliumNetworkPolicy" or _restricts_egress(doc)
        ):
            covered.add((doc.get("metadata") or {}).get("namespace", "default"))

    findings: list[Finding] = []
    flagged: set[str] = set()
    for path, doc in docs:
        if pod_spec(doc) is None or "K012" in _ignored(doc):
            continue
        ns = (doc.get("metadata") or {}).get("namespace", "default")
        if ns in covered or ns in flagged:
            continue
        flagged.add(ns)
        findings.append(Finding(
            "K012", "medium",
            f"No egress-restricting NetworkPolicy found for namespace '{ns}' in the scanned files",
            path, f"namespace/{ns}",
            "Add a default-deny egress NetworkPolicy and allow only DNS plus your egress proxy.",
        ))
    return findings
