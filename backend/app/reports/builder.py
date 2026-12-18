"""Rapports JSON et PDF (MOD-020).

Le rapport contient toujours : résumé, preuves, recommandations, limites,
couverture, domaines non évalués et versions (système, moteur, règles, score).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)
from xml.sax.saxutils import escape

from ..core.config import APP_NAME, APP_VERSION, get_settings
from ..database import repository as repo
from ..database.db import Database, dumps, now_iso
from ..schemas.diagnostics import DiagnosticDetail

SEV_LABEL = {"critical": "Critique", "high": "Élevée", "medium": "Moyenne", "low": "Faible", "info": "Info"}
CONF_LABEL = {"confirmed": "Confirmé", "high": "Confiance élevée", "medium": "Confiance moyenne",
              "low": "Confiance faible", "not_testable": "Non testable"}
SEV_COLOR = {"critical": "#B42318", "high": "#D9480F", "medium": "#B7791F", "low": "#2F6FB5", "info": "#5F6B7A"}

_FONT = "Helvetica"
_FONT_BOLD = "Helvetica-Bold"


def _register_fonts() -> None:
    global _FONT, _FONT_BOLD
    for reg, bold in (("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),):
        if Path(reg).exists() and Path(bold).exists():
            try:
                pdfmetrics.registerFont(TTFont("UDA", reg))
                pdfmetrics.registerFont(TTFont("UDA-Bold", bold))
                _FONT, _FONT_BOLD = "UDA", "UDA-Bold"
            except Exception:  # noqa: BLE001
                pass


def build_json(db: Database, diag_id: str) -> dict[str, Any]:
    detail = repo.get_detail(db, diag_id)
    if detail is None:
        raise KeyError(diag_id)
    from ..ai.service import list_analyses

    ai = [a.model_dump(mode="json") for a in list_analyses(db, diag_id) if a.status == "ok"][:1]
    return {
        "format": "ubuntu-doctor-ai.report/v1",
        "generated_at": now_iso(),
        "application": {"name": APP_NAME, "version": APP_VERSION},
        "versions": {"engine": detail.engine_version, "ruleset": detail.ruleset_version,
                     "score_formula": detail.score.formula_version if detail.score else None},
        "diagnostic": detail.model_dump(mode="json"),
        "measurements": [m.model_dump(mode="json") for m in repo.get_measurements(db, diag_id)],
        "ai_interpretation": ai[0] if ai else None,
        "disclaimer": "Ce rapport décrit des observations à un instant donné. Il ne garantit pas l'absence de panne.",
    }


def _styles():
    _register_fonts()
    ss = getSampleStyleSheet()
    base = ParagraphStyle("base", parent=ss["Normal"], fontName=_FONT, fontSize=9.5, leading=13, alignment=TA_LEFT)
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=8, leading=10.5, textColor=colors.HexColor("#4A5565")),
        "h1": ParagraphStyle("h1", parent=base, fontName=_FONT_BOLD, fontSize=20, leading=24, spaceAfter=4),
        "h2": ParagraphStyle("h2", parent=base, fontName=_FONT_BOLD, fontSize=13, leading=17, spaceBefore=10, spaceAfter=5,
                             textColor=colors.HexColor("#1F2A37")),
        "h3": ParagraphStyle("h3", parent=base, fontName=_FONT_BOLD, fontSize=10.5, leading=14, spaceBefore=4),
    }


def _p(text: Any, style) -> Paragraph:
    return Paragraph(escape(str(text if text is not None else "—")), style)


def _table(rows, widths, st, header=True) -> Table:
    t = Table([[c if isinstance(c, Paragraph) else _p(c, st["small"]) for c in r] for r in rows], colWidths=widths,
              repeatRows=1 if header else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D0D5DD")),
             ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F2F4F7")))
    t.setStyle(TableStyle(style))
    return t


def _fmt_bytes(n) -> str:
    if not isinstance(n, (int, float)):
        return "—"
    for u in ("o", "Ko", "Mo", "Go", "To"):
        if n < 1024:
            return f"{n:.1f} {u}"
        n /= 1024
    return f"{n:.1f} Po"


def build_pdf(detail: DiagnosticDetail, out_path: Path) -> Path:
    st = _styles()
    doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=f"{APP_NAME} — rapport {detail.id}", author=APP_NAME)
    W = A4[0] - 32 * mm
    s: list = []
    s.append(_p(APP_NAME, st["h1"]))
    s.append(_p(f"Rapport de diagnostic — profil {detail.profile.value} — {detail.started_at:%d/%m/%Y %H:%M} UTC"
                if detail.started_at else "Rapport de diagnostic", st["base"]))
    s.append(Spacer(1, 6))

    sysd = detail.system or {}
    s.append(_p("Machine", st["h2"]))
    s.append(_table([
        ["Système", sysd.get("os"), "Noyau", sysd.get("kernel")],
        ["Processeur", sysd.get("cpu"), "Mémoire", _fmt_bytes(sysd.get("memory_bytes"))],
        ["Fabricant / modèle", f"{sysd.get('vendor') or '—'} {sysd.get('model') or ''}", "Firmware",
         " ".join(str(v) for v in (sysd.get("firmware") or {}).values() if v) or "—"],
    ], [W * 0.18, W * 0.32, W * 0.14, W * 0.36], st, header=False))

    s.append(_p("Synthèse", st["h2"]))
    sc = detail.score
    if sc:
        val = f"{sc.value:g} / 100" if sc.value is not None else "non calculable"
        s.append(_p(f"Score indicatif : {val} — couverture {sc.coverage * 100:.0f} % — formule {sc.formula_version}", st["h3"]))
        s.append(_p(sc.disclaimer, st["small"]))
        if sc.not_evaluated:
            s.append(_p("Domaines non évalués : " + ", ".join(sc.not_evaluated), st["small"]))
        rows = [["Domaine", "Poids", "Évalué", "Pénalité", "Score"]]
        rows += [[d.domain, f"{d.weight:g}", ("partiel" if d.partial else "oui") if d.evaluated else "non", f"{d.penalty:g}",
                  f"{d.score:g}" if d.score is not None else "—"] for d in sc.domains]
        s.append(Spacer(1, 4))
        s.append(_table(rows, [W * 0.3, W * 0.15, W * 0.15, W * 0.2, W * 0.2], st))
    counts = ", ".join(f"{SEV_LABEL.get(k, k)} : {v}" for k, v in sorted(detail.counts.items()))
    s.append(Spacer(1, 4))
    s.append(_p(f"Constats : {counts or 'aucun'}", st["base"]))

    s.append(_p("Couverture des modules", st["h2"]))
    rows = [["Module", "Statut", "Couverture", "Durée", "Erreurs"]]
    rows += [[m.module, m.status, f"{m.coverage * 100:.0f} %", f"{m.duration_ms} ms", "; ".join(m.errors) or "—"]
             for m in detail.modules]
    s.append(_table(rows, [W * 0.18, W * 0.14, W * 0.14, W * 0.12, W * 0.42], st))

    actionable = [f for f in detail.findings if f.confidence.value != "not_testable"]
    limits = [f for f in detail.findings if f.confidence.value == "not_testable"]
    s.append(PageBreak())
    s.append(_p("Constats et recommandations", st["h2"]))
    if not actionable:
        s.append(_p("Aucune anomalie détectée par les règles sur les données disponibles.", st["base"]))
    for f in actionable:
        block = [Paragraph(f'<font color="{SEV_COLOR[f.severity.value]}">■</font> '
                           f'<b>{escape(f.title)}</b> — {SEV_LABEL[f.severity.value]} · {CONF_LABEL[f.confidence.value]}',
                           st["h3"])]
        if f.description:
            block.append(_p(f.description, st["base"]))
        if f.evidence:
            rows = [["Preuve", "Valeur", "Source", "Collecte"]]
            rows += [[e.metric, f"{e.observed_value}{(' ' + e.unit) if e.unit and e.unit not in ('count', 'boolean') else ''}",
                      e.source, f"{e.collected_at:%d/%m %H:%M:%S}"] for e in f.evidence]
            block.append(_table(rows, [W * 0.3, W * 0.2, W * 0.3, W * 0.2], st))
        if f.probable_causes:
            block.append(_p("Causes possibles : " + " ; ".join(f.probable_causes), st["small"]))
        for r in sorted(f.recommendations, key=lambda r: r.priority):
            block.append(_p(f"→ P{r.priority} {r.title}" + (f" — {r.description}" if r.description else ""), st["base"]))
        if f.limitations:
            block.append(_p("Limites : " + " ; ".join(f.limitations), st["small"]))
        block.append(_p(f"Règle {f.rule_id} v{f.rule_version} · id {f.id}", st["small"]))
        block.append(Spacer(1, 6))
        s.append(KeepTogether(block))

    s.append(_p("Limites du diagnostic", st["h2"]))
    if limits:
        for f in limits:
            s.append(_p(f"• {f.title} : {f.description or ''} " + " ; ".join(f.limitations), st["base"]))
    s.append(_p("Ce rapport décrit des observations à un instant donné, à partir des informations exposées par le "
                "matériel et le noyau. Il ne garantit pas l'absence de panne et ne remplace pas un test physique.",
                st["small"]))
    s.append(Spacer(1, 6))
    s.append(_p(f"{APP_NAME} {APP_VERSION} · moteur {detail.engine_version} · règles {detail.ruleset_version} · "
                f"session {detail.id}", st["small"]))

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont(_FONT, 7.5)
        canvas.setFillColor(colors.HexColor("#667085"))
        canvas.drawString(16 * mm, 9 * mm, f"{APP_NAME} — {detail.id}")
        canvas.drawRightString(A4[0] - 16 * mm, 9 * mm, f"page {d.page}")
        canvas.restoreState()

    doc.build(s, onFirstPage=footer, onLaterPages=footer)
    return out_path


def generate(db: Database, diag_id: str, fmt: str) -> Path:
    detail = repo.get_detail(db, diag_id)
    if detail is None:
        raise KeyError(diag_id)
    settings = get_settings()
    settings.ensure_dirs()
    rid = repo.new_id("rpt")
    path = settings.reports_dir / f"{diag_id}.{fmt}"
    if fmt == "pdf":
        build_pdf(detail, path)
    elif fmt == "json":
        path.write_text(json.dumps(build_json(db, diag_id), ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    else:
        raise ValueError("format non pris en charge")
    path.chmod(0o600)
    with db.tx() as c:
        c.execute("INSERT INTO reports(id, session_id, format, path, created_at) VALUES (?,?,?,?,?)",
                  (rid, diag_id, fmt, str(path), now_iso()))
    return path


__all__ = ["generate", "build_json", "build_pdf", "dumps"]
