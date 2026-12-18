"""Orchestration d'une session de diagnostic (CDC §7.1, §9.2).

Les sessions s'exécutent dans un thread dédié (une à la fois pour respecter
la charge de la machine). Les événements de progression sont publiés sur un
bus consommé par la WebSocket ; l'état reste interrogeable par polling.
"""
from __future__ import annotations

import asyncio
import json
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from ..collectors.base import CollectContext
from ..collectors.registry import select
from ..core.app_settings import get_app_settings
from ..core.config import APP_VERSION, get_settings
from ..database import repository as repo
from ..database.db import Database, dumps, now_iso
from ..schemas.diagnostics import DiagnosticRequest, ProgressEvent, SessionStatus
from .engine import MeasurementIndex, default_ruleset, evaluate
from .scoring import compute_score


# ------------------------------------------------------------------ bus d'événements
class EventBus:
    def __init__(self) -> None:
        self._subs: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = defaultdict(list)
        self._history: dict[str, list[dict]] = defaultdict(list)
        self._lock = threading.Lock()

    def publish(self, ev: ProgressEvent) -> None:
        payload = ev.model_dump()
        with self._lock:
            hist = self._history[ev.diagnostic_id]
            hist.append(payload)
            del hist[:-200]
            subs = list(self._subs.get(ev.diagnostic_id, []))
        for loop, q in subs:
            try:
                loop.call_soon_threadsafe(q.put_nowait, payload)
            except RuntimeError:
                pass

    def subscribe(self, diag_id: str) -> tuple[asyncio.Queue, list[dict]]:
        loop = asyncio.get_running_loop()
        q: asyncio.Queue = asyncio.Queue()
        with self._lock:
            self._subs[diag_id].append((loop, q))
            backlog = list(self._history.get(diag_id, []))
        return q, backlog

    def unsubscribe(self, diag_id: str, q: asyncio.Queue) -> None:
        with self._lock:
            self._subs[diag_id] = [(lp, qq) for lp, qq in self._subs.get(diag_id, []) if qq is not q]

    def history(self, diag_id: str) -> list[dict]:
        with self._lock:
            return list(self._history.get(diag_id, []))


@dataclass
class _Job:
    id: str
    cancel: threading.Event = field(default_factory=threading.Event)


class DiagnosticManager:
    def __init__(self, db: Database, bus: EventBus | None = None):
        self.db = db
        self.bus = bus or EventBus()
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="uda-diag")
        self._jobs: dict[str, _Job] = {}

    # -------------------------------------------------------------- API publique
    def start(self, req: DiagnosticRequest) -> str:
        rs = default_ruleset()
        sid = repo.upsert_system(self.db, None, None)
        diag_id = repo.new_id("diag")
        repo.create_session(self.db, diag_id, sid, req.test_level.value, req.model_dump(mode="json"), rs.version, APP_VERSION)
        job = _Job(diag_id)
        self._jobs[diag_id] = job
        self._pool.submit(self._run, job, req, sid)
        return diag_id

    def cancel(self, diag_id: str) -> bool:
        job = self._jobs.get(diag_id)
        if not job:
            return False
        job.cancel.set()
        return True

    def run_sync(self, req: DiagnosticRequest) -> str:
        """Exécution bloquante (tests, CLI)."""
        rs = default_ruleset()
        sid = repo.upsert_system(self.db, None, None)
        diag_id = repo.new_id("diag")
        repo.create_session(self.db, diag_id, sid, req.test_level.value, req.model_dump(mode="json"), rs.version, APP_VERSION)
        self._run(_Job(diag_id), req, sid)
        return diag_id

    # -------------------------------------------------------------- exécution
    def _emit(self, diag_id: str, event: str, progress: int, **kw) -> None:
        self.bus.publish(ProgressEvent(event=event, diagnostic_id=diag_id, progress=progress, **kw))

    def _run(self, job: _Job, req: DiagnosticRequest, system_id: str) -> None:
        diag_id = job.id
        db = self.db
        try:
            app = get_app_settings(db)
            settings = get_settings()
            repo.update_session(db, diag_id, status=SessionStatus.running.value, progress=1)
            self._emit(diag_id, "diagnostic_started", 1)
            ctx = CollectContext(
                host_root=settings.host_root, profile=req.test_level,
                log_window_hours=req.log_window_hours or app.diagnostics.log_window_hours,
                network_targets=req.network_targets or app.diagnostics.network_targets,
                cancelled=job.cancel.is_set,
            )
            collectors = select(req.test_level, req.modules)
            measurements = []
            data: dict[str, dict] = {}
            n = max(len(collectors), 1)
            for i, col in enumerate(collectors):
                if job.cancel.is_set():
                    repo.update_session(db, diag_id, status=SessionStatus.cancelled.value, completed_at=now_iso())
                    self._emit(diag_id, "diagnostic_failed", int(80 * i / n), message="annulé par l'utilisateur")
                    return
                self._emit(diag_id, "module_started", int(80 * i / n), module=col.module.value)
                out = col.run(ctx)
                repo.save_module(db, diag_id, out)
                measurements.extend(out.measurements)
                data[col.module.value] = out.data
                p = int(80 * (i + 1) / n)
                repo.update_session(db, diag_id, progress=p)
                self._emit(diag_id, "module_completed", p, module=col.module.value,
                           message=f"{out.status} ({len(out.measurements)} mesures)")

            res = evaluate(measurements, data, lang=app.language.value)
            idx = MeasurementIndex(measurements)
            score = compute_score(res.findings, idx, default_ruleset())
            repo.save_findings(db, diag_id, res.findings)
            for f in res.findings:
                self._emit(diag_id, "finding_detected", 85, finding_id=f.id, message=f.severity.value)
            repo.save_metrics_history(db, system_id, diag_id, measurements)
            sysinfo = _system_summary(idx, data)
            repo.upsert_system(db, sysinfo.get("os"), sysinfo.get("arch"))
            repo.update_session(db, diag_id, progress=90, score_json=score.model_dump_json(),
                                system_json=dumps(sysinfo), rule_errors_json=dumps(res.rule_errors))

            if req.include_ai and app.ai.provider.value != "disabled":
                self._emit(diag_id, "ai_analysis_started", 92)
                try:
                    from ..ai.service import run_analysis
                    from ..schemas.ai import AIAnalysisRequest

                    run_analysis(db, diag_id, AIAnalysisRequest(audience=app.audience,
                                                                consent_cloud=app.ai.cloud_consent))
                except Exception as exc:  # noqa: BLE001 - l'IA ne bloque jamais le diagnostic
                    self._emit(diag_id, "ai_analysis_started", 95, message=f"IA indisponible : {exc}")

            repo.update_session(db, diag_id, status=SessionStatus.completed.value, progress=100, completed_at=now_iso())
            self._emit(diag_id, "diagnostic_completed", 100,
                       message=json.dumps({"findings": len(res.findings), "score": score.value}))
        except Exception as exc:  # noqa: BLE001
            repo.update_session(db, diag_id, status=SessionStatus.failed.value, error=f"{type(exc).__name__}: {exc}",
                                completed_at=now_iso())
            self._emit(diag_id, "diagnostic_failed", 100, message=str(exc))
        finally:
            self._jobs.pop(diag_id, None)


def _system_summary(idx: MeasurementIndex, data: dict[str, dict]) -> dict:
    return {
        "os": idx.value("os_name"),
        "kernel": idx.value("kernel_release"),
        "arch": idx.value("architecture"),
        "cpu": idx.value("cpu_model"),
        "cpu_threads": idx.value("cpu_threads"),
        "memory_bytes": idx.value("mem_total_bytes"),
        "disks": [{k: d.get(k) for k in ("name", "model", "kind", "size_bytes")} for d in data.get("storage", {}).get("disks", [])],
        "gpus": data.get("gpu", {}).get("gpus", []),
        "vendor": idx.value("system_vendor"),
        "model": idx.value("system_model"),
        "firmware": {"vendor": idx.value("firmware_vendor"), "version": idx.value("firmware_version"),
                     "date": idx.value("firmware_date"), "mode": idx.value("firmware_mode")},
    }


_manager: DiagnosticManager | None = None


def get_manager() -> DiagnosticManager:
    global _manager
    if _manager is None:
        from ..database.db import get_db

        _manager = DiagnosticManager(get_db())
    return _manager


def reset_manager(m: DiagnosticManager | None) -> None:
    global _manager
    _manager = m
