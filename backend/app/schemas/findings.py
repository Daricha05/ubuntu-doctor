"""Modèle de constat (CDC §7.2, Annexe B)."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import Field

from .common import StrictModel, utcnow


class Severity(str, Enum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"
    info = "info"


SEVERITY_ORDER = {Severity.critical: 0, Severity.high: 1, Severity.medium: 2,
                  Severity.low: 3, Severity.info: 4}


class Confidence(str, Enum):
    confirmed = "confirmed"
    high = "high"
    medium = "medium"
    low = "low"
    not_testable = "not_testable"


class FindingStatus(str, Enum):
    open = "open"
    acknowledged = "acknowledged"
    resolved = "resolved"
    ignored = "ignored"


class Evidence(StrictModel):
    id: str | None = None
    metric: str
    observed_value: Any = None
    unit: str | None = None
    source: str
    collected_at: datetime = Field(default_factory=utcnow)
    note: str | None = None


class Recommendation(StrictModel):
    id: str | None = None
    priority: int = Field(ge=1, le=5)
    action_type: str
    title: str
    description: str | None = None
    requires_user_approval: bool = True
    repair_action_id: str | None = None  # action whitelistée associée
    repair_params: dict[str, str] = Field(default_factory=dict)


class Finding(StrictModel):
    id: str                      # identifiant de règle stable, ex. finding.storage.smart_media_errors
    uid: str | None = None       # identifiant unique en base
    rule_id: str
    rule_version: str
    module: str
    component: str | None = None
    title: str
    description: str | None = None
    severity: Severity
    confidence: Confidence
    status: FindingStatus = FindingStatus.open
    evidence: list[Evidence] = Field(default_factory=list)
    probable_causes: list[str] = Field(default_factory=list)
    recommendations: list[Recommendation] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    requires_physical_test: bool = False
    correlated_with: list[str] = Field(default_factory=list)
