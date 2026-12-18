from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import Field

from .common import Module, StrictModel
from .findings import Finding


class Profile(str, Enum):
    quick = "quick"
    standard = "standard"
    deep = "deep"


class SessionStatus(str, Enum):
    queued = "queued"
    running = "running"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class DiagnosticRequest(StrictModel):
    modules: list[Module] | None = None
    include_ai: bool = False
    test_level: Profile = Profile.standard
    log_window_hours: int | None = Field(default=None, ge=1, le=24 * 30)
    network_targets: list[str] | None = Field(default=None, max_length=5)


class DiagnosticAccepted(StrictModel):
    diagnostic_id: str
    status: SessionStatus
    progress: int = 0


class ModuleResult(StrictModel):
    module: str
    status: str                 # ok | partial | unavailable | failed | skipped
    duration_ms: int = 0
    coverage: float = 0.0       # 0..1 : part des mesures réellement obtenues
    errors: list[str] = Field(default_factory=list)


class DomainScore(StrictModel):
    domain: str
    weight: float
    score: float | None          # None = non évalué
    evaluated: bool
    partial: bool = False       # certains modules du domaine sans données
    penalty: float = 0.0


class HealthScore(StrictModel):
    value: float | None
    formula_version: str
    coverage: float
    domains: list[DomainScore]
    not_evaluated: list[str]
    disclaimer: str = (
        "Indicateur synthétique calculé par règles déterministes. "
        "Ce n'est pas une probabilité de panne."
    )


class DiagnosticSummary(StrictModel):
    id: str
    system_id: str
    profile: Profile
    status: SessionStatus
    progress: int
    started_at: datetime | None = None
    completed_at: datetime | None = None
    ruleset_version: str
    engine_version: str
    modules: list[ModuleResult] = Field(default_factory=list)
    score: HealthScore | None = None
    counts: dict[str, int] = Field(default_factory=dict)
    error: str | None = None


class DiagnosticDetail(DiagnosticSummary):
    findings: list[Finding] = Field(default_factory=list)
    system: dict[str, Any] = Field(default_factory=dict)


class ProgressEvent(StrictModel):
    event: str
    diagnostic_id: str
    progress: int
    module: str | None = None
    finding_id: str | None = None
    message: str | None = None
