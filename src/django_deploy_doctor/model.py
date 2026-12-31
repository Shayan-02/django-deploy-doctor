"""Stable report model, shared by scanners and renderers."""
from dataclasses import dataclass, asdict
from typing import Literal

Severity = Literal["error", "warning", "info", "pass", "unknown"]


@dataclass(frozen=True)
class Finding:
    code: str
    severity: Severity
    message: str
    recommendation: str = ""
    path: str | None = None
    line: int | None = None
    confidence: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)
