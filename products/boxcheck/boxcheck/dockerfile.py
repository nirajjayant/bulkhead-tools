"""Dockerfile checks."""
from __future__ import annotations

import re

from .model import Finding, looks_like_inline_secret

_PIPE_TO_SHELL = re.compile(r"(curl|wget)\b[^|;&]*\|\s*(sudo\s+)?(ba|z|da)?sh\b")
_INSTALL_SUDO = re.compile(r"(apt-get|apt|apk|yum|dnf|microdnf)\b[^;&|]*\b(install|add)\b[^;&|]*\bsudo\b")


def _instructions(text: str) -> list[tuple[str, str]]:
    """Return (INSTRUCTION, args) pairs with line continuations joined."""
    out: list[tuple[str, str]] = []
    buf = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not buf and (not line or line.startswith("#")):
            continue
        if line.startswith("#"):
            continue  # comment inside a continued instruction
        if line.endswith("\\"):
            buf += line[:-1] + " "
            continue
        buf += line
        parts = buf.split(None, 1)
        if parts:
            out.append((parts[0].upper(), parts[1] if len(parts) > 1 else ""))
        buf = ""
    return out


def _is_root(user: str) -> bool:
    name = user.split(":")[0].strip()
    return name in ("root", "0")


def check_dockerfile(path: str, text: str) -> list[Finding]:
    findings: list[Finding] = []
    target = "image"

    def add(rule: str, severity: str, title: str, fix: str) -> None:
        findings.append(Finding(rule, severity, title, path, target, fix))

    instructions = _instructions(text)
    stage_names: set[str] = set()
    final_user: str | None = None

    for op, args in instructions:
        if op == "FROM":
            final_user = None  # each stage starts from the base image's user
            tokens = [t for t in args.split() if not t.startswith("--")]
            if not tokens:
                continue
            image = tokens[0]
            if len(tokens) >= 3 and tokens[1].upper() == "AS":
                stage_names.add(tokens[2].lower())
            if image.lower() in stage_names or image.lower() == "scratch" or image.startswith("$"):
                continue
            if "@sha256:" in image:
                continue
            last = image.rsplit("/", 1)[-1]
            if ":" not in last or last.endswith(":latest"):
                add("DF002", "medium", f"Base image '{image}' is unpinned (no tag or :latest)",
                    "Pin a specific version tag, ideally with an @sha256 digest.")
            else:
                add("DF007", "low", f"Base image '{image}' is pinned by tag but not by digest",
                    "Append @sha256:<digest> so a re-tagged image cannot change what you run.")
        elif op == "USER":
            final_user = args.strip()
        elif op in ("ENV", "ARG"):
            for name, value in _env_pairs(op, args):
                if looks_like_inline_secret(name, value):
                    add("DF003", "high", f"Secret-looking value baked into image via {op} {name}",
                        "Inject secrets at runtime (secret mounts or a broker); never bake them into layers.")
        elif op == "RUN":
            if _PIPE_TO_SHELL.search(args):
                add("DF004", "medium", "RUN pipes a downloaded script straight into a shell",
                    "Download, verify a checksum, then execute; or install from a pinned package.")
            if _INSTALL_SUDO.search(args):
                add("DF005", "medium", "Image installs sudo",
                    "Remove sudo; an agent sandbox should have no path back to root.")
        elif op == "ADD":
            if re.search(r"https?://", args):
                add("DF006", "low", "ADD fetches a remote URL without verification",
                    "Use RUN with curl plus a checksum check, or COPY a vendored file.")

    if any(op == "FROM" for op, _ in instructions):
        if final_user is None:
            add("DF001", "high", "No USER instruction in the final stage; container runs as root by default",
                "Create an unprivileged user and add 'USER <uid>' before the entrypoint.")
        elif _is_root(final_user):
            add("DF001", "high", "Final stage explicitly runs as root",
                "Switch to an unprivileged numeric UID with 'USER 10001'.")
    return findings


def _env_pairs(op: str, args: str) -> list[tuple[str, str | None]]:
    args = args.strip()
    if "=" not in args:
        parts = args.split(None, 1)
        if op == "ENV" and len(parts) == 2:
            return [(parts[0], parts[1])]
        return [(parts[0], None)] if parts else []
    pairs = []
    for token in re.findall(r'(\w+)=("[^"]*"|\'[^\']*\'|\S*)', args):
        pairs.append((token[0], token[1].strip("\"'")))
    return pairs
