"""Sessions de diagnostic, constats, progression temps réel, IA."""
from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from fastapi import Path as PathParam

from ...ai import service as ai_service
from ...database import repository as repo
from ...database.db import get_db
from ...diagnostics.pipeline import get_manager
from ...schemas.ai import AIAnalysisRequest, AIAnalysisResponse, AIPayloadPreview
from ...schemas.common import StrictModel
from ...schemas.diagnostics import (
    DiagnosticAccepted, DiagnosticDetail, DiagnosticRequest, DiagnosticSummary, Profile, SessionStatus,
)
from ...schemas.findings import Finding, FindingStatus

router = APIRouter(prefix="/diagnostics", tags=["diagnostics"])
_ID = r"^diag_[0-9a-f]{16}$"
DiagId = Annotated[str, PathParam(pattern=_ID)]


def _start(req: DiagnosticRequest) -> DiagnosticAccepted:
    diag_id = get_manager().start(req)
    return DiagnosticAccepted(diagnostic_id=diag_id, status=SessionStatus.queued, progress=0)


@router.post("/quick", status_code=status.HTTP_202_ACCEPTED, response_model=DiagnosticAccepted)
def start_quick(req: DiagnosticRequest | None = None) -> DiagnosticAccepted:
    req = req or DiagnosticRequest()
    req.test_level = Profile.quick
    return _start(req)


@router.post("/full", status_code=status.HTTP_202_ACCEPTED, response_model=DiagnosticAccepted)
def start_full(req: DiagnosticRequest) -> DiagnosticAccepted:
    if req.test_level == Profile.quick:
        req.test_level = Profile.standard
    return _start(req)


@router.get("/latest", response_model=DiagnosticSummary | None)
def latest() -> DiagnosticSummary | None:
    return repo.latest_completed(get_db())


@router.get("/{diag_id}", response_model=DiagnosticDetail)
def get_diagnostic(diag_id: DiagId) -> DiagnosticDetail:
    d = repo.get_detail(get_db(), diag_id)
    if d is None:
        raise HTTPException(404, "diagnostic introuvable")
    return d


@router.get("/{diag_id}/findings", response_model=list[Finding])
def findings(diag_id: DiagId, severity: str | None = Query(None, pattern="^(critical|high|medium|low|info)$"),
             confidence: str | None = Query(None, pattern="^(confirmed|high|medium|low|not_testable)$"),
             module: str | None = Query(None, pattern="^[a-z_]{2,20}$"),
             state: str | None = Query(None, alias="status", pattern="^(open|acknowledged|resolved|ignored)$")) -> list[Finding]:
    if repo.get_summary(get_db(), diag_id) is None:
        raise HTTPException(404, "diagnostic introuvable")
    return repo.get_findings(get_db(), diag_id, severity, confidence, module, state)


class FindingStatusUpdate(StrictModel):
    status: FindingStatus


@router.patch("/findings/{uid}")
def update_finding(uid: str, body: FindingStatusUpdate) -> dict:
    if not repo.set_finding_status(get_db(), uid, body.status.value):
        raise HTTPException(404, "constat introuvable")
    return {"uid": uid, "status": body.status}


@router.get("/{diag_id}/measurements")
def measurements(diag_id: DiagId) -> list[dict]:
    return [m.model_dump(mode="json") for m in repo.get_measurements(get_db(), diag_id)]


@router.get("/{diag_id}/modules-data")
def modules_data(diag_id: DiagId) -> dict:
    return repo.get_module_data(get_db(), diag_id)


@router.post("/{diag_id}/cancel")
def cancel(diag_id: DiagId) -> dict:
    return {"cancelled": get_manager().cancel(diag_id)}


@router.get("/{diag_id}/events")
def events(diag_id: DiagId) -> dict:
    """Repli de polling si la WebSocket est interrompue."""
    s = repo.get_summary(get_db(), diag_id)
    if s is None:
        raise HTTPException(404, "diagnostic introuvable")
    return {"status": s.status, "progress": s.progress, "events": get_manager().bus.history(diag_id)}


@router.post("/{diag_id}/ai-analysis", response_model=AIAnalysisResponse)
def ai_analysis(diag_id: DiagId, req: AIAnalysisRequest) -> AIAnalysisResponse:
    if repo.get_summary(get_db(), diag_id) is None:
        raise HTTPException(404, "diagnostic introuvable")
    return ai_service.run_analysis(get_db(), diag_id, req)


@router.post("/{diag_id}/ai-preview", response_model=AIPayloadPreview)
def ai_preview(diag_id: DiagId, req: AIAnalysisRequest) -> AIPayloadPreview:
    if repo.get_summary(get_db(), diag_id) is None:
        raise HTTPException(404, "diagnostic introuvable")
    return ai_service.preview_payload(get_db(), diag_id, req)


@router.get("/{diag_id}/ai-analyses", response_model=list[AIAnalysisResponse])
def ai_list(diag_id: DiagId) -> list[AIAnalysisResponse]:
    return ai_service.list_analyses(get_db(), diag_id)


ws_router = APIRouter()


@ws_router.websocket("/ws/diagnostics/{diag_id}")
async def ws_progress(ws: WebSocket, diag_id: str) -> None:
    await ws.accept()
    bus = get_manager().bus
    q, backlog = bus.subscribe(diag_id)
    try:
        for ev in backlog:
            await ws.send_json(ev)
        s = repo.get_summary(get_db(), diag_id)
        if s and s.status in (SessionStatus.completed, SessionStatus.failed, SessionStatus.cancelled) and not backlog:
            await ws.send_json({"event": "diagnostic_completed" if s.status == SessionStatus.completed else "diagnostic_failed",
                                "diagnostic_id": diag_id, "progress": 100})
            await ws.close()
            return
        while True:
            ev = await asyncio.wait_for(q.get(), timeout=600)
            await ws.send_json(ev)
            if ev["event"] in ("diagnostic_completed", "diagnostic_failed"):
                await ws.close()
                return
    except (WebSocketDisconnect, asyncio.TimeoutError):
        pass
    finally:
        bus.unsubscribe(diag_id, q)
