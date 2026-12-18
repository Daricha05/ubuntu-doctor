"""Contrat de sortie de l'IA (CDC §8.3, §8.5).

Le schéma est strict : tout champ inconnu fait échouer la validation.
L'IA ne peut ni modifier une gravité ni déclencher une action.
"""
from __future__ import annotations

from enum import Enum

from pydantic import Field

from .common import StrictModel


class Audience(str, Enum):
    particulier = "particulier"
    technicien = "technicien"


class AIProviderKind(str, Enum):
    disabled = "disabled"
    local = "local"
    cloud = "cloud"


class AIExplanation(StrictModel):
    finding_id: str
    explanation: str = Field(max_length=2000)
    facts: list[str] = Field(default_factory=list, max_length=10)
    possible_causes: list[str] = Field(default_factory=list, max_length=10)
    complementary_tests: list[str] = Field(default_factory=list, max_length=10)
    evidence_refs: list[str] = Field(default_factory=list, max_length=20)


class AIResult(StrictModel):
    summary: str = Field(max_length=4000)
    explanations: list[AIExplanation] = Field(default_factory=list, max_length=50)
    cross_findings: list[str] = Field(default_factory=list, max_length=10)
    missing_data: list[str] = Field(default_factory=list, max_length=20)
    cited_findings: list[str] = Field(default_factory=list, max_length=50)


class AIAnalysisRequest(StrictModel):
    audience: Audience = Audience.particulier
    question: str | None = Field(default=None, max_length=1000)
    consent_cloud: bool = False


class AIPayloadPreview(StrictModel):
    provider: AIProviderKind
    model: str | None
    destination: str | None
    payload: dict


class AIAnalysisResponse(StrictModel):
    id: str
    provider: AIProviderKind
    model: str | None
    prompt_version: str
    result: AIResult | None
    status: str          # ok | disabled | invalid_output | provider_error | consent_required
    error: str | None = None
