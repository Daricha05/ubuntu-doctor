"""Prévisualisation -> approbation explicite -> exécution via Polkit -> contrôle post-action."""
from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timedelta, timezone

from ..core.config import get_settings
from ..core.redact import redact_text
from ..database import repository as repo
from ..database.db import Database, dumps, now_iso
from ..schemas.repair import RepairExecuteRequest, RepairPreview, RepairPreviewRequest, RepairResult
from .catalog import CATALOG, ParamError

PREVIEW_TTL_S = 600


class RepairError(ValueError):
    pass


def list_actions() -> list[dict]:
    return [{"id": a.id, "title": a.title, "category": a.category.value, "description": a.description,
             "reversible": a.reversible, "requires_privileges": a.requires_privileges} for a in CATALOG.values()]


def preview(db: Database, req: RepairPreviewRequest) -> RepairPreview:
    action = CATALOG.get(req.action_id)
    if action is None:
        raise RepairError("action inconnue ou non autorisée")
    try:
        params = action.validate(req.params)
    except ParamError as exc:
        raise RepairError(str(exc)) from exc
    impacts = list(action.impacts) + action.extra_warnings(params)
    helper = str(get_settings().helper_path)
    display = " ".join(["pkexec", helper, *action.helper_args(params)])
    pid = repo.new_id("rep")
    p = RepairPreview(preview_id=pid, action_id=action.id, title=action.title, category=action.category,
                      description=action.description, impacts=impacts, reversible=action.reversible,
                      requires_privileges=action.requires_privileges, command_display=display, params=params,
                      estimated=action.estimate(params), expires_in_s=PREVIEW_TTL_S)
    sid = repo.upsert_system(db, None, None)
    expires = (datetime.now(timezone.utc) + timedelta(seconds=PREVIEW_TTL_S)).isoformat()
    with db.tx() as c:
        c.execute("INSERT INTO repair_actions(id, system_id, action_id, params_json, preview_json, approval, status, "
                  "finding_uid, created_at, expires_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (pid, sid, action.id, dumps(params), p.model_dump_json(), None, "previewed", req.finding_uid,
                   now_iso(), expires))
    return p


def _log(db: Database, rid: str, command: str, output: str, code: int | None, post: dict | None) -> None:
    with db.tx() as c:
        c.execute("INSERT INTO repair_logs(repair_action_id, command, output_redacted, exit_status, post_check_json, created_at) "
                  "VALUES (?,?,?,?,?,?)", (rid, command, output, code, dumps(post) if post is not None else None, now_iso()))


def execute(db: Database, req: RepairExecuteRequest) -> RepairResult:
    row = db.one("SELECT * FROM repair_actions WHERE id = ?", (req.preview_id,))
    if row is None:
        raise RepairError("prévisualisation introuvable")
    if row["status"] != "previewed":
        raise RepairError("cette prévisualisation a déjà été utilisée")
    if datetime.fromisoformat(row["expires_at"]) < datetime.now(timezone.utc):
        raise RepairError("prévisualisation expirée : relancez la prévisualisation")
    if not req.approved:
        with db.tx() as c:
            c.execute("UPDATE repair_actions SET status='rejected', approval='refused' WHERE id = ?", (row["id"],))
        return RepairResult(repair_action_id=row["id"], status="rejected")

    action = CATALOG[row["action_id"]]
    params = json.loads(row["params_json"])
    # Revalidation au moment de l'exécution (l'état a pu changer depuis l'aperçu)
    try:
        params = action.validate(params)
    except ParamError as exc:
        raise RepairError(str(exc)) from exc
    helper = get_settings().helper_path
    args = ["pkexec", str(helper), *action.helper_args(params)]
    with db.tx() as c:
        c.execute("UPDATE repair_actions SET status='approved', approval=? WHERE id = ?", (now_iso(), row["id"]))

    if req.dry_run:
        _log(db, row["id"], " ".join(args), "dry-run : aucune commande exécutée", None, None)
        with db.tx() as c:
            c.execute("UPDATE repair_actions SET status='dry_run' WHERE id = ?", (row["id"],))
        return RepairResult(repair_action_id=row["id"], status="dry_run", output_redacted="Simulation : aucune modification.")

    if not helper.exists():
        msg = f"helper privilégié absent ({helper}) : installez le paquet .deb"
        _log(db, row["id"], " ".join(args), msg, None, None)
        with db.tx() as c:
            c.execute("UPDATE repair_actions SET status='failed' WHERE id = ?", (row["id"],))
        return RepairResult(repair_action_id=row["id"], status="failed", output_redacted=msg)

    try:
        proc = subprocess.run(args, capture_output=True, timeout=600, check=False,  # noqa: S603 - argv fixe
                              env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C",
                                   "DISPLAY": os.environ.get("DISPLAY", ""),
                                   "XAUTHORITY": os.environ.get("XAUTHORITY", "")})
        out = redact_text((proc.stdout + proc.stderr).decode("utf-8", "replace"))[-8000:]
        code = proc.returncode
    except subprocess.TimeoutExpired:
        out, code = "délai dépassé", None
    post = action.post_check(params) if code == 0 else None
    status = "succeeded" if code == 0 else "failed"
    _log(db, row["id"], " ".join(args), out, code, post)
    with db.tx() as c:
        c.execute("UPDATE repair_actions SET status=? WHERE id = ?", (status, row["id"]))
    return RepairResult(repair_action_id=row["id"], status=status, exit_status=code, output_redacted=out, post_check=post)


def history(db: Database, limit: int = 50) -> list[dict]:
    rows = db.query("SELECT a.id, a.action_id, a.status, a.created_at, a.params_json, l.exit_status, l.post_check_json "
                    "FROM repair_actions a LEFT JOIN repair_logs l ON l.repair_action_id = a.id "
                    "ORDER BY a.created_at DESC LIMIT ?", (limit,))
    return [{**dict(r), "params": json.loads(r["params_json"]),
             "post_check": json.loads(r["post_check_json"]) if r["post_check_json"] else None} for r in rows]
