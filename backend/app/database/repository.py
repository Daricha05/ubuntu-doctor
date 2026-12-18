"""Opérations de persistance (sessions, mesures, constats, historique)."""
from __future__ import annotations

import hashlib
import json
import socket
import uuid
from typing import Any, Iterable

from ..collectors.base import CollectorOutput
from ..core.redact import pseudonymize
from ..schemas.common import Measurement
from ..schemas.diagnostics import DiagnosticDetail, DiagnosticSummary, HealthScore, ModuleResult
from ..schemas.findings import Finding, FindingStatus
from .db import Database, dumps, now_iso


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def machine_fingerprint() -> str:
    for p in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            mid = open(p).read().strip()
            if mid:
                return hashlib.sha256(("uda:" + mid).encode()).hexdigest()[:16]
        except OSError:
            continue
    return hashlib.sha256(("uda:" + socket.gethostname()).encode()).hexdigest()[:16]


# ------------------------------------------------------------------ systems
def upsert_system(db: Database, distribution: str | None, arch: str | None) -> str:
    sid = f"sys_{machine_fingerprint()}"
    with db.tx() as c:
        row = c.execute("SELECT id FROM systems WHERE id = ?", (sid,)).fetchone()
        if row:
            c.execute("UPDATE systems SET distribution = COALESCE(?, distribution), architecture = COALESCE(?, architecture) "
                      "WHERE id = ?", (distribution, arch, sid))
        else:
            c.execute("INSERT INTO systems(id, hostname_pseudo, distribution, architecture, created_at) VALUES (?,?,?,?,?)",
                      (sid, pseudonymize(socket.gethostname()), distribution, arch, now_iso()))
    return sid


# ------------------------------------------------------------------ sessions
def create_session(db: Database, session_id: str, system_id: str, profile: str, request: dict,
                   ruleset_version: str, engine_version: str) -> None:
    with db.tx() as c:
        c.execute("INSERT INTO diagnostic_sessions(id, system_id, profile, status, progress, request_json, started_at, "
                  "ruleset_version, engine_version) VALUES (?,?,?,?,?,?,?,?,?)",
                  (session_id, system_id, profile, "queued", 0, dumps(request), now_iso(), ruleset_version, engine_version))


_SESSION_COLS = {"status", "progress", "completed_at", "score_json", "system_json", "rule_errors_json", "error"}


def update_session(db: Database, session_id: str, **fields: Any) -> None:
    cols = [k for k in fields if k in _SESSION_COLS]
    if not cols:
        return
    sets = ", ".join(f"{k} = ?" for k in cols)
    with db.tx() as c:
        c.execute(f"UPDATE diagnostic_sessions SET {sets} WHERE id = ?", [fields[k] for k in cols] + [session_id])  # noqa: S608


def save_module(db: Database, session_id: str, out: CollectorOutput) -> None:
    with db.tx() as c:
        c.execute("INSERT INTO diagnostic_modules(session_id, module, status, duration_ms, coverage, errors_json, data_json) "
                  "VALUES (?,?,?,?,?,?,?)",
                  (session_id, out.module.value, out.status, out.duration_ms, out.coverage, dumps(out.errors), dumps(out.data)))
        c.executemany(
            "INSERT INTO measurements(session_id, collector_id, component, metric, value_json, unit, source, status, quality, "
            "collected_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            [(session_id, m.collector_id, m.component, m.metric, dumps(m.value), m.unit, m.source, m.status.value,
              m.quality, m.collected_at.isoformat()) for m in out.measurements])
        if out.module.value == "hardware":
            sid = c.execute("SELECT system_id FROM diagnostic_sessions WHERE id = ?", (session_id,)).fetchone()["system_id"]
            for comp in out.data.get("components", []):
                props = comp.get("properties", {})
                c.execute("INSERT INTO hardware_components(system_id, session_id, type, vendor, model, properties_json) "
                          "VALUES (?,?,?,?,?,?)", (sid, session_id, comp["type"], props.get("vendor"), props.get("model"),
                                                   dumps(props)))


def save_metrics_history(db: Database, system_id: str, session_id: str, measurements: Iterable[Measurement]) -> int:
    rows = []
    for m in measurements:
        if m.status.value == "ok" and isinstance(m.value, (int, float)) and not isinstance(m.value, bool):
            rows.append((system_id, session_id, m.metric, m.component, float(m.value), m.unit, m.collected_at.isoformat()))
    with db.tx() as c:
        c.executemany("INSERT INTO metrics_history(system_id, session_id, metric, component, value, unit, recorded_at) "
                      "VALUES (?,?,?,?,?,?,?)", rows)
    return len(rows)


def save_findings(db: Database, session_id: str, findings: list[Finding]) -> None:
    with db.tx() as c:
        for i, f in enumerate(findings):
            f.uid = f.uid or new_id("fnd")
            for j, e in enumerate(f.evidence):
                e.id = e.id or f"ev_{f.uid[4:]}_{j}"
            for j, r in enumerate(f.recommendations):
                r.id = r.id or f"rec_{f.uid[4:]}_{j}"
            c.execute("INSERT INTO findings(uid, session_id, finding_id, rule_id, rule_version, module, severity, confidence, "
                      "title, status, finding_json) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (f.uid, session_id, f.id, f.rule_id, f.rule_version, f.module, f.severity.value, f.confidence.value,
                       f.title, f.status.value, f.model_dump_json()))
            c.executemany("INSERT INTO evidence(finding_uid, metric, value_json, unit, source, collected_at) VALUES (?,?,?,?,?,?)",
                          [(f.uid, e.metric, dumps(e.observed_value), e.unit, e.source, e.collected_at.isoformat())
                           for e in f.evidence])
            c.executemany("INSERT INTO recommendations(finding_uid, priority, action_type, description) VALUES (?,?,?,?)",
                          [(f.uid, r.priority, r.action_type, r.title) for r in f.recommendations])


def _summary_from_row(db: Database, row) -> DiagnosticSummary:
    mods = db.query("SELECT module, status, duration_ms, coverage, errors_json FROM diagnostic_modules WHERE session_id = ? "
                    "ORDER BY id", (row["id"],))
    counts = {r["severity"]: r["n"] for r in db.query(
        "SELECT severity, COUNT(*) AS n FROM findings WHERE session_id = ? GROUP BY severity", (row["id"],))}
    return DiagnosticSummary(
        id=row["id"], system_id=row["system_id"], profile=row["profile"], status=row["status"], progress=row["progress"],
        started_at=row["started_at"], completed_at=row["completed_at"], ruleset_version=row["ruleset_version"],
        engine_version=row["engine_version"],
        modules=[ModuleResult(module=m["module"], status=m["status"], duration_ms=m["duration_ms"], coverage=m["coverage"],
                              errors=json.loads(m["errors_json"])) for m in mods],
        score=HealthScore.model_validate_json(row["score_json"]) if row["score_json"] else None,
        counts=counts, error=row["error"],
    )


def get_summary(db: Database, session_id: str) -> DiagnosticSummary | None:
    row = db.one("SELECT * FROM diagnostic_sessions WHERE id = ?", (session_id,))
    return _summary_from_row(db, row) if row else None


def get_findings(db: Database, session_id: str, severity: str | None = None, confidence: str | None = None,
                 module: str | None = None, status: str | None = None) -> list[Finding]:
    sql = "SELECT finding_json, status FROM findings WHERE session_id = ?"
    params: list[Any] = [session_id]
    for col, val in (("severity", severity), ("confidence", confidence), ("module", module), ("status", status)):
        if val:
            sql += f" AND {col} = ?"
            params.append(val)
    out = []
    for r in db.query(sql + " ORDER BY rowid", params):
        f = Finding.model_validate_json(r["finding_json"])
        f.status = FindingStatus(r["status"])
        out.append(f)
    return out


def get_detail(db: Database, session_id: str) -> DiagnosticDetail | None:
    row = db.one("SELECT * FROM diagnostic_sessions WHERE id = ?", (session_id,))
    if not row:
        return None
    s = _summary_from_row(db, row)
    return DiagnosticDetail(**s.model_dump(), findings=get_findings(db, session_id),
                            system=json.loads(row["system_json"]) if row["system_json"] else {})


def get_module_data(db: Database, session_id: str) -> dict[str, dict]:
    return {r["module"]: json.loads(r["data_json"]) for r in db.query(
        "SELECT module, data_json FROM diagnostic_modules WHERE session_id = ?", (session_id,))}


def get_measurements(db: Database, session_id: str) -> list[Measurement]:
    rows = db.query("SELECT * FROM measurements WHERE session_id = ? ORDER BY id", (session_id,))
    return [Measurement(collector_id=r["collector_id"], component=r["component"], metric=r["metric"],
                        value=json.loads(r["value_json"]) if r["value_json"] else None, unit=r["unit"],
                        source=r["source"], status=r["status"], quality=r["quality"], collected_at=r["collected_at"])
            for r in rows]


def list_sessions(db: Database, limit: int = 50, offset: int = 0) -> list[DiagnosticSummary]:
    rows = db.query("SELECT * FROM diagnostic_sessions ORDER BY started_at DESC, rowid DESC LIMIT ? OFFSET ?", (limit, offset))
    return [_summary_from_row(db, r) for r in rows]


def latest_completed(db: Database) -> DiagnosticSummary | None:
    row = db.one("SELECT * FROM diagnostic_sessions WHERE status = 'completed' ORDER BY completed_at DESC, rowid DESC LIMIT 1")
    return _summary_from_row(db, row) if row else None


def delete_session(db: Database, session_id: str) -> bool:
    with db.tx() as c:
        return c.execute("DELETE FROM diagnostic_sessions WHERE id = ?", (session_id,)).rowcount > 0


def set_finding_status(db: Database, uid: str, status: str) -> bool:
    with db.tx() as c:
        return c.execute("UPDATE findings SET status = ? WHERE uid = ?", (status, uid)).rowcount > 0


def metric_history(db: Database, system_id: str, metric: str, component: str | None = None, limit: int = 200) -> list[dict]:
    sql = "SELECT component, value, unit, recorded_at FROM metrics_history WHERE system_id = ? AND metric = ?"
    params: list[Any] = [system_id, metric]
    if component:
        sql += " AND component = ?"
        params.append(component)
    rows = db.query(sql + " ORDER BY recorded_at DESC LIMIT ?", params + [limit])
    return [dict(r) for r in rows][::-1]


def compare_sessions(db: Database, a: str, b: str) -> dict:
    fa = {f.id: f for f in get_findings(db, a)}
    fb = {f.id: f for f in get_findings(db, b)}
    sa, sb = get_summary(db, a), get_summary(db, b)
    changed = []
    for k in fa.keys() & fb.keys():
        if fa[k].severity != fb[k].severity or fa[k].confidence != fb[k].confidence:
            changed.append({"id": k, "before": {"severity": fa[k].severity, "confidence": fa[k].confidence},
                            "after": {"severity": fb[k].severity, "confidence": fb[k].confidence}})
    return {
        "before": a, "after": b,
        "score_before": sa.score.value if sa and sa.score else None,
        "score_after": sb.score.value if sb and sb.score else None,
        "resolved": [{"id": k, "title": fa[k].title, "severity": fa[k].severity} for k in sorted(fa.keys() - fb.keys())],
        "new": [{"id": k, "title": fb[k].title, "severity": fb[k].severity} for k in sorted(fb.keys() - fa.keys())],
        "persisting": sorted(fa.keys() & fb.keys()),
        "changed": changed,
        "ruleset_versions": [sa.ruleset_version if sa else None, sb.ruleset_version if sb else None],
    }


# ------------------------------------------------------------------ settings
def get_setting(db: Database, key: str) -> Any:
    r = db.one("SELECT value FROM app_settings WHERE key = ?", (key,))
    return json.loads(r["value"]) if r else None


def set_setting(db: Database, key: str, value: Any) -> None:
    with db.tx() as c:
        c.execute("INSERT INTO app_settings(key, value, updated_at) VALUES (?,?,?) "
                  "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                  (key, dumps(value), now_iso()))


def delete_all_user_data(db: Database) -> None:
    with db.tx() as c:
        for t in ("reports", "ai_analyses", "repair_logs", "repair_actions", "metrics_history", "diagnostic_sessions",
                  "hardware_components", "systems", "app_settings"):
            c.execute(f"DELETE FROM {t}")  # noqa: S608 - liste fixe
