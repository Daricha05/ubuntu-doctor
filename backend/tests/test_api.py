"""API locale : sécurité, parcours diagnostic complet, rapports, réparation, paramètres."""
from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app

from .conftest import TOKEN

BASE = "http://127.0.0.1:8765"
H = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def client(isolated_settings):
    with TestClient(create_app(get_settings()), base_url=BASE) as c:
        yield c


def wait_done(client, diag_id, timeout=180):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = client.get(f"/api/v1/diagnostics/{diag_id}/events", headers=H)
        assert r.status_code == 200
        if r.json()["status"] in ("completed", "failed", "cancelled"):
            return r.json()
        time.sleep(0.3)
    raise AssertionError("diagnostic trop long")


# ------------------------------------------------------------------ sécurité
def test_health_is_public_but_minimal(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200 and set(r.json()) == {"status", "version"}


def test_token_required(client):
    assert client.get("/api/v1/settings").status_code == 401
    assert client.get("/api/v1/settings", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/api/v1/settings", headers=H).status_code == 200


def test_foreign_origin_and_host_rejected(client):
    r = client.get("/api/v1/settings", headers={**H, "Origin": "https://evil.example"})
    assert r.status_code == 403
    r = client.get("/api/v1/settings", headers={**H, "Host": "evil.example:8765"})
    assert r.status_code == 403  # protection DNS rebinding
    r = client.get("/api/v1/settings", headers={**H, "Origin": "tauri://localhost"})
    assert r.status_code == 200


def test_no_generic_shell_endpoint(client):
    paths = set(client.app.openapi()["paths"])
    assert "/api/v1/repair/execute" in paths
    paths.discard("/api/v1/repair/execute")  # exécution d'une action pré-approuvée du catalogue fermé
    assert not any(k in p for p in paths for k in ("exec", "shell", "command", "run"))


def test_oversized_request_rejected(client):
    r = client.put("/api/v1/settings", headers={**H, "Content-Type": "application/json"}, content=b"{" + b" " * 300_000 + b"}")
    assert r.status_code == 413


def test_invalid_input_rejected(client):
    r = client.post("/api/v1/diagnostics/full", headers=H, json={"modules": ["cpu"], "test_level": "standard",
                                                                  "network_targets": ["-c 1000 evil"]})
    assert r.status_code == 202  # cibles invalides : ignorées par le collecteur, jamais passées en option
    r = client.post("/api/v1/diagnostics/full", headers=H, json={"modules": ["rm -rf"], "test_level": "standard"})
    assert r.status_code == 422
    r = client.post("/api/v1/diagnostics/full", headers=H, json={"unknown_field": 1})
    assert r.status_code == 422
    assert client.get("/api/v1/diagnostics/../../etc/passwd", headers=H).status_code in (404, 422)


# ------------------------------------------------------------------ parcours complet
def test_quick_diagnostic_full_flow(client):
    r = client.post("/api/v1/diagnostics/quick", headers=H, json={"include_ai": False})
    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "queued" and body["diagnostic_id"].startswith("diag_")
    did = body["diagnostic_id"]
    ev = wait_done(client, did)
    assert ev["status"] == "completed"
    names = [e["event"] for e in ev["events"]]
    assert names[0] == "diagnostic_started" and names[-1] == "diagnostic_completed" and "module_completed" in names

    d = client.get(f"/api/v1/diagnostics/{did}", headers=H).json()
    assert d["profile"] == "quick" and d["ruleset_version"] and d["score"]["formula_version"]
    assert d["score"]["disclaimer"] and "coverage" in d["score"]
    assert {m["module"] for m in d["modules"]} >= {"cpu", "memory", "storage", "system"}
    assert "logs" not in {m["module"] for m in d["modules"]}  # profil rapide
    for f in d["findings"]:
        assert f["evidence"] or f["limitations"], f["id"]  # preuve ou limite explicite (critère 26)
        assert f["confidence"] and f["severity"]

    ms = client.get(f"/api/v1/diagnostics/{did}/measurements", headers=H).json()
    assert ms and all({"collector_id", "metric", "source", "status", "collected_at"} <= set(x) for x in ms)

    lst = client.get("/api/v1/history", headers=H).json()
    assert lst[0]["id"] == did
    assert client.get("/api/v1/diagnostics/latest", headers=H).json()["id"] == did

    pdf = client.get(f"/api/v1/reports/{did}/pdf", headers=H)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    js = client.get(f"/api/v1/reports/{did}", headers=H).json()
    assert js["versions"]["ruleset"] and js["measurements"] and js["disclaimer"]

    # IA désactivée par défaut : le diagnostic reste complet
    ai = client.post(f"/api/v1/diagnostics/{did}/ai-analysis", headers=H, json={}).json()
    assert ai["status"] == "disabled"

    # comparaison et suppression
    r2 = client.post("/api/v1/diagnostics/quick", headers=H)
    did2 = r2.json()["diagnostic_id"]
    wait_done(client, did2)
    cmp = client.get(f"/api/v1/history/compare?a={did}&b={did2}", headers=H).json()
    assert {"resolved", "new", "persisting", "score_before", "score_after"} <= set(cmp)
    assert client.delete(f"/api/v1/history/{did}", headers=H).status_code == 200
    assert client.get(f"/api/v1/diagnostics/{did}", headers=H).status_code == 404


def test_websocket_progress(client):
    did = client.post("/api/v1/diagnostics/quick", headers=H, json={"modules": ["memory", "cpu"]}).json()["diagnostic_id"]
    events = []
    with client.websocket_connect(f"ws://127.0.0.1:8765/api/v1/ws/diagnostics/{did}?token={TOKEN}") as ws:
        while True:
            ev = ws.receive_json()
            events.append(ev["event"])
            if ev["event"] in ("diagnostic_completed", "diagnostic_failed"):
                break
    assert events[-1] == "diagnostic_completed"


def test_websocket_requires_token(client):
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("ws://127.0.0.1:8765/api/v1/ws/diagnostics/diag_0000000000000000") as ws:
            ws.receive_json()


def test_collector_failure_is_isolated(client, monkeypatch):
    from app.collectors.memory import MemoryCollector

    def boom(self, ctx, out):
        raise RuntimeError("capteur en panne")

    monkeypatch.setattr(MemoryCollector, "collect", boom)
    did = client.post("/api/v1/diagnostics/quick", headers=H, json={"modules": ["memory", "cpu"]}).json()["diagnostic_id"]
    assert wait_done(client, did)["status"] == "completed"
    d = client.get(f"/api/v1/diagnostics/{did}", headers=H).json()
    mem = next(m for m in d["modules"] if m["module"] == "memory")
    assert mem["status"] == "failed" and "capteur en panne" in mem["errors"][0]


# ------------------------------------------------------------------ paramètres
def test_settings_roundtrip_never_leaks_api_key(client):
    s = client.get("/api/v1/settings", headers=H).json()
    assert s["ai"]["provider"] == "disabled" and s["ai"]["cloud_api_key_set"] is False
    r = client.put("/api/v1/settings", headers=H, json={"language": "en", "cloud_api_key": "sk-secret-123"})
    assert r.status_code == 200
    assert "sk-secret-123" not in r.text and r.json()["ai"]["cloud_api_key_set"] is True
    assert client.get("/api/v1/settings", headers=H).json()["language"] == "en"
    bad = client.put("/api/v1/settings", headers=H, json={"ai": {"provider": "local", "local_url": "http://10.0.0.5:11434"}})
    assert bad.status_code == 422


# ------------------------------------------------------------------ réparation
def test_repair_requires_preview_and_explicit_approval(client):
    assert client.post("/api/v1/repair/preview", headers=H, json={"action_id": "format_disk"}).status_code == 422
    assert client.post("/api/v1/repair/preview", headers=H,
                       json={"action_id": "restart_failed_unit", "params": {"unit": "ssh.service; reboot"}}).status_code == 422
    p = client.post("/api/v1/repair/preview", headers=H, json={"action_id": "journal_vacuum", "params": {"days": "30"}})
    assert p.status_code == 200
    prev = p.json()
    assert prev["impacts"] and prev["command_display"].startswith("pkexec ") and prev["params"] == {"days": "30"}

    refused = client.post("/api/v1/repair/execute", headers=H, json={"preview_id": prev["preview_id"], "approved": False})
    assert refused.json()["status"] == "rejected"
    again = client.post("/api/v1/repair/execute", headers=H, json={"preview_id": prev["preview_id"], "approved": True})
    assert again.status_code == 409  # aperçu à usage unique

    p2 = client.post("/api/v1/repair/preview", headers=H, json={"action_id": "apt_clean"}).json()
    dry = client.post("/api/v1/repair/execute", headers=H, json={"preview_id": p2["preview_id"], "approved": True,
                                                                  "dry_run": True}).json()
    assert dry["status"] == "dry_run"
    p3 = client.post("/api/v1/repair/preview", headers=H, json={"action_id": "apt_clean"}).json()
    real = client.post("/api/v1/repair/execute", headers=H, json={"preview_id": p3["preview_id"], "approved": True}).json()
    assert real["status"] == "failed" and "helper" in real["output_redacted"]  # helper non installé en test
    hist = client.get("/api/v1/repair/history", headers=H).json()
    assert {h["status"] for h in hist} >= {"rejected", "dry_run", "failed"}


def test_capabilities(client):
    caps = client.get("/api/v1/system/capabilities", headers=H).json()
    assert any(t["command"] == "smartctl" for t in caps["tools"]) and "missing_packages" in caps


def test_purge_requires_confirmation(client):
    assert client.post("/api/v1/history/purge", headers=H, json={"confirm": False}).status_code == 400
    assert client.post("/api/v1/history/purge", headers=H, json={"confirm": True}).json() == {"purged": True}


def test_live_snapshot_is_fast_and_complete(client):
    import time as _t

    client.get("/api/v1/system/live", headers=H)  # amorçage
    t0 = _t.monotonic()
    r = client.get("/api/v1/system/live", headers=H)
    assert r.status_code == 200 and _t.monotonic() - t0 < 1.5
    d = r.json()
    assert {"ts", "cpu", "memory", "disk", "network", "thermal", "top_processes"} <= set(d)
    assert len(d["cpu"]["per_core_pct"]) == d["cpu"]["threads"]
    assert 0 <= d["memory"]["used_pct"] <= 100
