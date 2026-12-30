"""Shared types for boxcheck."""
from __future__ import annotations

from dataclasses import asdict, dataclass

SEVERITIES = ("low", "medium", "high", "critical")
PENALTY = {"critical": 30, "high": 15, "medium": 7, "low": 2}


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str
    title: str
    file: str
    target: str  # service / container / stage the finding applies to
    fix: str

    def to_dict(self) -> dict:
        return asdict(self)


def score(findings: list[Finding]) -> int:
    return max(0, 100 - sum(PENALTY[f.severity] for f in findings))


def grade(points: int) -> str:
    for floor, letter in ((90, "A"), (75, "B"), (60, "C"), (40, "D")):
        if points >= floor:
            return letter
    return "F"


SECRET_NAME_HINTS = ("SECRET", "TOKEN", "PASSWORD", "PASSWD", "API_KEY", "APIKEY", "PRIVATE_KEY", "ACCESS_KEY")


def looks_like_inline_secret(name: str, value: object) -> bool:
    """True when an env var with a secret-looking name carries a literal value.

    Variable references (${VAR}, $VAR) and empty values are not literals.
    """
    if value is None:
        return False
    text = str(value).strip()
    if not text or text.startswith("$"):
        return False
    upper = name.upper()
    return any(hint in upper for hint in SECRET_NAME_HINTS)
