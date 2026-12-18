"""Historique, rapports, réparation, paramètres."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from fastapi import Path as PathParam
from fastapi.responses import FileResponse

from ...core.app_settings import get_app_settings, store_api_key, update_app_settings
from ...database import repository as repo
from ...database.db import get_db
from ...repair import service as repair_service
from ...reports.builder import build_json, generate
from ...schemas.common import StrictModel
from ...schemas.diagnostics import DiagnosticSummary
from ...schemas.repair import RepairExecuteRequest, RepairPreview, RepairPreviewRequest, RepairResult
from ...schemas.settings import AppSettings, AppSettingsUpdate

DiagId = Annotated[str, PathParam(pattern=r"^diag_[0-9a-f]{16}$")]

# ------------------------------------------------------------------ historique
history = APIRouter(prefix="/history", tags=["history"])


@history.get("", response_model=list[DiagnosticSummary])
def list_history(limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)) -> list[DiagnosticSummary]:
    return repo.list_sessions(get_db(), limit, offset)


@history.get("/compare")
def compare(a: str = Query(pattern=r"^diag_[0-9a-f]{16}$"), b: str = Query(pattern=r"^diag_[0-9a-f]{16}$")) -> dict:
    db = get_db()
    if not repo.get_summary(db, a) or not repo.get_summary(db, b):
        raise HTTPException(404, "diagnostic introuvable")
    return repo.compare_sessions(db, a, b)


@history.get("/metrics")
def metrics(metric: str = Query(pattern=r"^[a-z0-9_]{2,64}$"), component: str | None = Query(None, max_length=200)) -> list[dict]:
    db = get_db()
    sid = repo.upsert_system(db, None, None)
    return repo.metric_history(db, sid, metric, component)


@history.delete("/{diag_id}")
def delete(diag_id: DiagId) -> dict:
    if not repo.delete_session(get_db(), diag_id):
        raise HTTPException(404, "diagnostic introuvable")
    return {"deleted": diag_id}


class ConfirmDelete(StrictModel):
    confirm: bool


@history.post("/purge")
def purge(body: ConfirmDelete) -> dict:
    """Suppression de toutes les données locales (CDC §10.1, §12.3)."""
    if not body.confirm:
        raise HTTPException(400, "confirmation requise")
    from ...core.config import get_settings

    repo.delete_all_user_data(get_db())
    store_api_key(None)
    for f in get_settings().reports_dir.glob("*"):
        f.unlink(missing_ok=True)
    return {"purged": True}


# ------------------------------------------------------------------ rapports
reports = APIRouter(prefix="/reports", tags=["reports"])


@reports.get("/{diag_id}")
def read_report(diag_id: DiagId) -> dict:
    try:
        return build_json(get_db(), diag_id)
    except KeyError:
        raise HTTPException(404, "diagnostic introuvable") from None


@reports.get("/{diag_id}/pdf")
def report_pdf(diag_id: DiagId) -> FileResponse:
    try:
        path = generate(get_db(), diag_id, "pdf")
    except KeyError:
        raise HTTPException(404, "diagnostic introuvable") from None
    return FileResponse(path, media_type="application/pdf", filename=f"ubuntu-doctor-{diag_id}.pdf")


@reports.get("/{diag_id}/json")
def report_json_file(diag_id: DiagId) -> FileResponse:
    try:
        path = generate(get_db(), diag_id, "json")
    except KeyError:
        raise HTTPException(404, "diagnostic introuvable") from None
    return FileResponse(path, media_type="application/json", filename=f"ubuntu-doctor-{diag_id}.json")


# ------------------------------------------------------------------ réparation
repair = APIRouter(prefix="/repair", tags=["repair"])


@repair.get("/actions")
def actions() -> list[dict]:
    return repair_service.list_actions()


@repair.post("/preview", response_model=RepairPreview)
def preview(req: RepairPreviewRequest) -> RepairPreview:
    try:
        return repair_service.preview(get_db(), req)
    except repair_service.RepairError as exc:
        raise HTTPException(422, str(exc)) from None


@repair.post("/execute", response_model=RepairResult)
def execute(req: RepairExecuteRequest) -> RepairResult:
    try:
        return repair_service.execute(get_db(), req)
    except repair_service.RepairError as exc:
        raise HTTPException(409, str(exc)) from None


@repair.get("/history")
def repair_history() -> list[dict]:
    return repair_service.history(get_db())


# ------------------------------------------------------------------ paramètres
settings = APIRouter(prefix="/settings", tags=["settings"])


@settings.get("", response_model=AppSettings)
def read_settings() -> AppSettings:
    return get_app_settings(get_db())


@settings.put("", response_model=AppSettings)
def write_settings(upd: AppSettingsUpdate) -> AppSettings:
    s = update_app_settings(get_db(), upd)
    get_db().apply_retention(s.retention.metrics_days, s.retention.sessions_days)
    return s
