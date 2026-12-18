"""Runner sûr, expurgation, configuration."""
from __future__ import annotations

import pytest

from app.core import runner
from app.core.config import load_settings
from app.core.redact import pseudonymize, redact_text
from app.core.runner import CommandNotAllowed, RunStatus, run


def test_runner_refuses_non_whitelisted_commands():
    for bad in (["bash", "-c", "id"], ["rm", "-rf", "/"], ["/usr/bin/lsblk"], [], "lsblk"):
        with pytest.raises(CommandNotAllowed):
            run(bad)  # type: ignore[arg-type]


def test_runner_does_not_interpret_shell_metacharacters():
    r = run(["uname", "-r; echo pwned"])
    # uname reçoit l'argument littéral et échoue : aucune commande injectée n'est exécutée
    assert r.status != RunStatus.ok
    assert "pwned" not in r.stdout


def test_runner_reports_missing_tool(monkeypatch):
    monkeypatch.setattr(runner, "which", lambda name: None)
    r = run(["smartctl", "-j", "-H", "/dev/sda"])
    assert r.status == RunStatus.unavailable


def test_runner_ok():
    r = run(["uname", "-s"])
    assert r.ok and r.stdout.strip() == "Linux"


def test_runner_rejects_newlines_in_args():
    with pytest.raises(CommandNotAllowed):
        run(["ping", "-c", "1", "1.1.1.1\nrm"])


def test_redaction_masks_personal_data():
    text = ("Failed password for alice from 203.0.113.7 port 22; mail bob@example.org; "
            "/home/alice/.ssh/id_rsa; mac 00:1a:2b:3c:4d:5e; token=abc123SECRET; "
            "uuid 123e4567-e89b-12d3-a456-426614174000; Serial Number: WD-XYZ123; lan 192.168.1.20")
    out = redact_text(text, extra_names={"alice"})
    for leaked in ("203.0.113.7", "bob@example.org", "/home/alice", "00:1a:2b", "abc123SECRET", "123e4567",
                   "WD-XYZ123", "192.168.1.20", "alice"):
        assert leaked not in out, leaked
    assert "127.0.0.1" in redact_text("listen 127.0.0.1")


def test_pseudonymize_is_stable():
    assert pseudonymize("host1") == pseudonymize("host1") != pseudonymize("host2")


def test_settings_refuse_non_loopback(monkeypatch):
    monkeypatch.setenv("UDA_HOST", "0.0.0.0")
    with pytest.raises(RuntimeError):
        load_settings()
