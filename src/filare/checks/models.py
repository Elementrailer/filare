"""Finding and report models for design-graph checks."""

from __future__ import annotations

from enum import Enum
from typing import List

from pydantic import BaseModel, Field


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class Finding(BaseModel):
    check: str
    severity: Severity
    message: str
    subjects: List[str] = Field(default_factory=list)


class CheckReport(BaseModel):
    findings: List[Finding] = Field(default_factory=list)

    def count(self, severity: Severity) -> int:
        return sum(1 for finding in self.findings if finding.severity == severity)

    @property
    def ok(self) -> bool:
        return self.count(Severity.ERROR) == 0
