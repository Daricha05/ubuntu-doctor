"""Service d'analyse IA : consentement, minimisation, validation stricte (CDC §8.3, §8.5)."""
from __future__ import annotations

import json

import httpx
from pydantic import ValidationError

from ..core.app_settings import get_app_settings, load_api_key
from ..database import repository as repo
from ..database.db import Database, dumps, now_iso
from ..schemas.ai import (
    AIAnalysisRequest, AIAnalysisResponse, AIPayloadPreview, AIProviderKind, AIResult,
)
from .prompts import PROMPT_VERSION, build_messages, build_payload, output_schema
from .providers import ProviderError, make_provider

MAX_ATTEMPTS = 2

# Point d'injection pour les tests (transport HTTP simulé)
_TEST_TRANSPORT: httpx.BaseTransport | None = None


def set_test_transport(t: httpx.BaseTransport | None) -> None:
    global _TEST_TRANSPORT
    _TEST_TRANSPORT = t


class InvalidAIOutput(ValueError):
    pass


def validate_output(raw: str, known_findings: set[str], known_evidence: set[str]) -> AIResult:
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):]
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as exc:
        raise InvalidAIOutput(f"JSON invalide : {exc}") from exc
    try:
        result = AIResult.model_validate(doc)
    except ValidationError as exc:
        raise InvalidAIOutput(f"schéma non respecté : {exc.error_count()} erreur(s)") from exc
    cited = set(result.cited_findings) | {e.finding_id for e in result.explanations}
    unknown = cited - known_findings
    if unknown:
        raise InvalidAIOutput(f"constats inconnus cités : {sorted(unknown)[:5]}")
    bad_ev = {ref for e in result.explanations for ref in e.evidence_refs} - known_evidence
    if bad_ev:
        raise InvalidAIOutput(f"preuves inconnues citées : {sorted(bad_ev)[:5]}")
    if result.explanations and not result.cited_findings:
        result.cited_findings = sorted({e.finding_id for e in result.explanations})
    return result


def _context(db: Database, diag_id: str, req: AIAnalysisRequest):
    detail = repo.get_detail(db, diag_id)
    if detail is None:
        raise KeyError(diag_id)
    coverage = {"value": detail.score.coverage if detail.score else None,
                "not_evaluated": detail.score.not_evaluated if detail.score else []}
    payload = build_payload(detail.findings, detail.system, coverage, req.audience, req.question)
    return detail, payload


def preview_payload(db: Database, diag_id: str, req: AIAnalysisRequest) -> AIPayloadPreview:
    """Permet à l'utilisateur de voir exactement ce qui serait envoyé (CDC §12.3)."""
    app = get_app_settings(db)
    _, payload = _context(db, diag_id, req)
    cfg = app.ai
    model = cfg.local_model if cfg.provider == AIProviderKind.local else cfg.cloud_model if cfg.provider == AIProviderKind.cloud else None
    dest = cfg.local_url if cfg.provider == AIProviderKind.local else cfg.cloud_base_url if cfg.provider == AIProviderKind.cloud else None
    return AIPayloadPreview(provider=cfg.provider, model=model, destination=dest, payload=payload)


def _save(db: Database, resp: AIAnalysisResponse, diag_id: str) -> AIAnalysisResponse:
    with db.tx() as c:
        c.execute("INSERT INTO ai_analyses(id, session_id, provider, model, prompt_version, status, result_json, error, created_at) "
                  "VALUES (?,?,?,?,?,?,?,?,?)",
                  (resp.id, diag_id, resp.provider.value, resp.model, resp.prompt_version, resp.status,
                   resp.result.model_dump_json() if resp.result else None, resp.error, now_iso()))
    return resp


def run_analysis(db: Database, diag_id: str, req: AIAnalysisRequest) -> AIAnalysisResponse:
    app = get_app_settings(db)
    cfg = app.ai
    aid = repo.new_id("ai")
    base = dict(id=aid, provider=cfg.provider, prompt_version=PROMPT_VERSION)

    if cfg.provider == AIProviderKind.disabled:
        return AIAnalysisResponse(**base, model=None, result=None, status="disabled",
                                  error="Assistant IA désactivé : le diagnostic déterministe reste complet.")
    if cfg.provider == AIProviderKind.cloud and not (cfg.cloud_consent and req.consent_cloud):
        return AIAnalysisResponse(**base, model=cfg.cloud_model, result=None, status="consent_required",
                                  error="Consentement explicite requis avant tout envoi vers un service cloud.")
    detail, payload = _context(db, diag_id, req)
    known_f = {f.id for f in detail.findings}
    known_e = {e.id for f in detail.findings for e in f.evidence if e.id}
    try:
        provider = make_provider(cfg, load_api_key(), _TEST_TRANSPORT)
    except ProviderError as exc:
        return _save(db, AIAnalysisResponse(**base, model=None, result=None, status="provider_error", error=str(exc)), diag_id)
    model = provider.model if provider else None

    last_err = None
    for _ in range(MAX_ATTEMPTS):
        try:
            raw = provider.complete(build_messages(payload, req.audience, last_err), output_schema())
        except ProviderError as exc:
            return _save(db, AIAnalysisResponse(**base, model=model, result=None, status="provider_error",
                                                error=str(exc)), diag_id)
        try:
            result = validate_output(raw, known_f, known_e)
            return _save(db, AIAnalysisResponse(**base, model=model, result=result, status="ok"), diag_id)
        except InvalidAIOutput as exc:
            last_err = str(exc)
    return _save(db, AIAnalysisResponse(**base, model=model, result=None, status="invalid_output", error=last_err), diag_id)


def list_analyses(db: Database, diag_id: str) -> list[AIAnalysisResponse]:
    rows = db.query("SELECT * FROM ai_analyses WHERE session_id = ? ORDER BY created_at DESC", (diag_id,))
    return [AIAnalysisResponse(id=r["id"], provider=r["provider"], model=r["model"], prompt_version=r["prompt_version"],
                               status=r["status"], error=r["error"],
                               result=AIResult.model_validate_json(r["result_json"]) if r["result_json"] else None)
            for r in rows]


__all__ = ["run_analysis", "preview_payload", "validate_output", "list_analyses", "dumps"]
