"""Analyse des journaux système (MOD-015).

Les messages sont regroupés, classés par motif connu puis EXPURGÉS avant
tout stockage. Le contenu des journaux est une donnée non fiable.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict

from ..core.redact import redact_text
from ..core.runner import RunStatus, run
from ..schemas.common import CollectStatus, Module
from ..schemas.diagnostics import Profile
from .base import CollectContext, Collector, CollectorOutput

# motif -> (expression, composant lié)
PATTERNS: dict[str, tuple[re.Pattern[str], str]] = {
    "storage_io_error": (re.compile(r"(I/O error|blk_update_request|Buffer I/O error|critical medium error)", re.I), "storage"),
    "ata_error": (re.compile(r"ata\d+(\.\d+)?: (failed command|exception Emask|SError|hard resetting link)", re.I), "storage"),
    "nvme_error": (re.compile(r"nvme\d*.*(timeout|resetting controller|I/O \d+ QID|controller is down)", re.I), "storage"),
    "fs_error": (re.compile(r"(EXT4-fs error|BTRFS (error|critical)|XFS .*(corruption|metadata I/O error))", re.I), "storage"),
    "mce": (re.compile(r"(Machine check|mce: \[Hardware Error\]|Hardware Error)", re.I), "cpu"),
    "thermal": (re.compile(r"(temperature above threshold|cpu clock throttled|thermal.*critical)", re.I), "thermal"),
    "oom": (re.compile(r"(Out of memory|oom-kill|invoked oom-killer|Killed process \d+)", re.I), "memory"),
    "gpu_error": (re.compile(r"(GPU hang|amdgpu.*(timeout|ring .* timeout|GPU reset)|NVRM: Xid|i915.*GPU HANG)", re.I), "gpu"),
    "segfault": (re.compile(r"segfault at", re.I), "system"),
    "usb_error": (re.compile(r"usb \d+-[\d.]+: (device descriptor read|device not accepting address|reset)", re.I), "hardware"),
}


def normalize(msg: str) -> str:
    """Clé de regroupement : chiffres et identifiants hexadécimaux neutralisés."""
    s = re.sub(r"0x[0-9a-fA-F]+", "0x#", msg)
    s = re.sub(r"\d+", "#", s)
    return s[:200]


def classify(msg: str) -> str | None:
    for name, (rx, _) in PATTERNS.items():
        if rx.search(msg):
            return name
    return None


def analyze_messages(messages: list[tuple[str, str]]) -> dict:
    """messages = [(identifiant, texte)]"""
    groups: dict[str, dict] = {}
    by_pattern: Counter[str] = Counter()
    examples: dict[str, list[str]] = defaultdict(list)
    for ident, text in messages:
        key = f"{ident}|{normalize(text)}"
        g = groups.setdefault(key, {"source": ident, "sample": text, "count": 0, "pattern": classify(text)})
        g["count"] += 1
        if g["pattern"]:
            by_pattern[g["pattern"]] += 1
            if len(examples[g["pattern"]]) < 3:
                examples[g["pattern"]].append(text)
    top = sorted(groups.values(), key=lambda g: g["count"], reverse=True)[:25]
    return {"total": len(messages), "groups": top, "by_pattern": dict(by_pattern), "examples": dict(examples)}


class LogsCollector(Collector):
    id = "logs.journal"
    module = Module.logs
    profiles = frozenset({Profile.standard, Profile.deep})

    def collect(self, ctx: CollectContext, out: CollectorOutput) -> None:
        hours = ctx.log_window_hours if ctx.profile != Profile.deep else max(ctx.log_window_hours, 24 * 7)
        msgs: list[tuple[str, str]] = []
        source = "journalctl"
        res = run(["journalctl", "-p", "3", "-o", "json", "--no-pager", "-q", "--since", f"-{hours}h",
                   "-n", "5000"], timeout=45)
        if res.ok:
            for line in res.stdout.splitlines():
                try:
                    e = json.loads(line)
                except json.JSONDecodeError:
                    continue
                text = e.get("MESSAGE")
                if isinstance(text, list):  # messages binaires
                    continue
                ident = e.get("SYSLOG_IDENTIFIER") or e.get("_COMM") or ("kernel" if e.get("_TRANSPORT") == "kernel" else "?")
                if text:
                    msgs.append((str(ident), str(text)))
            quality = None
            # Sans appartenance aux groupes adm/systemd-journal, seuls les journaux utilisateur sont visibles.
            if "not seeing messages from other users" in res.stderr.lower() or "No journal files" in res.stderr:
                quality = "accès partiel aux journaux (groupe adm/systemd-journal requis pour le journal système)"
        else:
            source = "dmesg"
            quality = f"journalctl indisponible ({res.status.value})"
            dm = run(["dmesg", "--level=err,crit,alert,emerg", "-x"], timeout=15)
            if dm.ok:
                msgs = [("kernel", ln.split("]", 1)[-1].strip()) for ln in dm.stdout.splitlines() if ln.strip()]
            else:
                st = CollectStatus.permission_denied if dm.status == RunStatus.permission_denied or \
                    "Operation not permitted" in dm.stderr else CollectStatus(dm.status.value)
                out.missing("log_errors_total", source="journalctl/dmesg", status=st,
                            quality="journaux inaccessibles (droits ou outil manquant)")
                return

        analysis = analyze_messages(msgs)
        out.add("log_errors_total", analysis["total"], unit="count", source=source,
                quality=quality or f"priorité err et plus, fenêtre {hours} h")
        out.add("log_window_hours", hours, unit="h", source=source)
        for pattern in PATTERNS:
            out.add("log_pattern_count", analysis["by_pattern"].get(pattern, 0), unit="count",
                    source=source, component=f"log:{pattern}")
        # Expurgation AVANT stockage / affichage
        out.data["groups"] = [
            {**g, "sample": redact_text(g["sample"])[:400]} for g in analysis["groups"]
        ]
        out.data["examples"] = {k: [redact_text(x)[:400] for x in v] for k, v in analysis["examples"].items()}
        out.data["pattern_components"] = {k: comp for k, (_, comp) in PATTERNS.items()}
