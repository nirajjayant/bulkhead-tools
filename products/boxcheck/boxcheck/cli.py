"""boxcheck command line interface."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

from . import __version__
from .compose import check_compose
from .dockerfile import check_dockerfile
from .k8s import check_network_policies, check_workload
from .model import SEVERITIES, Finding, grade, score

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".terraform", "charts"}


def is_dockerfile(path: Path) -> bool:
    name = path.name.lower()
    return name == "dockerfile" or name.startswith("dockerfile.") or name.endswith(".dockerfile") or name == "containerfile"


def collect(paths: list[str]) -> list[Path]:
    files: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_file():
            files.append(p)
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if any(part in SKIP_DIRS for part in child.parts):
                    continue
                if child.is_file() and (is_dockerfile(child) or child.suffix in (".yml", ".yaml")):
                    files.append(child)
        else:
            raise FileNotFoundError(raw)
    return files


def scan(paths: list[str]) -> tuple[list[Finding], list[str], list[str]]:
    """Return (findings, scanned files, warnings)."""
    findings: list[Finding] = []
    scanned: list[str] = []
    warnings: list[str] = []
    k8s_docs: list[tuple[str, dict]] = []

    for path in collect(paths):
        label = str(path)
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            warnings.append(f"{label}: unreadable ({exc})")
            continue

        if is_dockerfile(path):
            findings += check_dockerfile(label, text)
            scanned.append(label)
            continue

        try:
            docs = [d for d in yaml.safe_load_all(text) if isinstance(d, dict)]
        except yaml.YAMLError:
            warnings.append(f"{label}: skipped, not plain YAML (templated?)")
            continue

        matched = False
        for doc in docs:
            if isinstance(doc.get("services"), dict) and "kind" not in doc:
                findings += check_compose(label, doc)
                matched = True
            elif "kind" in doc and "apiVersion" in doc:
                items = doc.get("items") if doc.get("kind") == "List" else [doc]
                for item in items or []:
                    if isinstance(item, dict):
                        k8s_docs.append((label, item))
                        findings += check_workload(label, item)
                        matched = True
        if matched:
            scanned.append(label)

    findings += check_network_policies(k8s_docs)
    order = {s: i for i, s in enumerate(reversed(SEVERITIES))}
    findings.sort(key=lambda f: (order[f.severity], f.file, f.target, f.rule))
    return findings, scanned, warnings


def render_text(findings: list[Finding], scanned: list[str], warnings: list[str]) -> str:
    points = score(findings)
    lines = [f"boxcheck {__version__}  |  {len(scanned)} file(s) scanned", ""]
    if not scanned:
        lines.append("No Dockerfiles, Compose files or Kubernetes manifests found.")
    for f in findings:
        lines.append(f"[{f.severity.upper():8}] {f.rule}  {f.title}")
        lines.append(f"            at  {f.file} ({f.target})")
        lines.append(f"            fix {f.fix}")
    if findings:
        lines.append("")
    counts = {s: sum(1 for f in findings if f.severity == s) for s in reversed(SEVERITIES)}
    summary = ", ".join(f"{n} {s}" for s, n in counts.items() if n) or "no findings"
    if scanned:
        lines.append(f"Containment score: {points}/100 (grade {grade(points)})  |  {summary}")
    for w in warnings:
        lines.append(f"warning: {w}")
    return "\n".join(lines)


def render_markdown(findings: list[Finding], scanned: list[str], warnings: list[str]) -> str:
    points = score(findings)
    lines = ["# Sandbox containment report", "",
             f"**Score:** {points}/100 (grade {grade(points)})  ", f"**Files scanned:** {len(scanned)}", ""]
    if findings:
        lines += ["| Severity | Rule | Finding | Where | Fix |", "|---|---|---|---|---|"]
        for f in findings:
            cells = [f.severity, f.rule, f.title, f"`{f.file}` ({f.target})", f.fix]
            lines.append("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |")
    else:
        lines.append("No findings.")
    for w in warnings:
        lines.append(f"\n> warning: {w}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="boxcheck",
        description="Audit Dockerfiles, Compose files and Kubernetes manifests for AI agent sandbox containment.",
    )
    parser.add_argument("paths", nargs="+", help="files or directories to scan")
    parser.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    parser.add_argument("--fail-on", choices=SEVERITIES, default="high",
                        help="exit 1 if any finding is at or above this severity (default: high)")
    parser.add_argument("--version", action="version", version=f"boxcheck {__version__}")
    args = parser.parse_args(argv)

    try:
        findings, scanned, warnings = scan(args.paths)
    except FileNotFoundError as exc:
        print(f"boxcheck: no such file or directory: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        points = score(findings)
        print(json.dumps({"version": __version__, "score": points, "grade": grade(points), "files": scanned,
                          "warnings": warnings, "findings": [f.to_dict() for f in findings]}, indent=2))
    elif args.format == "markdown":
        print(render_markdown(findings, scanned, warnings))
    else:
        print(render_text(findings, scanned, warnings))

    threshold = SEVERITIES.index(args.fail_on)
    return 1 if any(SEVERITIES.index(f.severity) >= threshold for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
