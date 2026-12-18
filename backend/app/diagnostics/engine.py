"""Moteur de règles déterministe (MOD-016, CDC §7).

Pipeline : mesures normalisées -> règles par domaine -> constats avec preuves
-> corrélation inter-domaines -> score. Le moteur est la seule autorité sur
la gravité, la confiance et le score.
"""
from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Iterable

from ..core.config import get_settings
from ..schemas.common import CollectStatus, Measurement
from ..schemas.findings import (
    SEVERITY_ORDER, Confidence, Evidence, Finding, Recommendation, Severity,
)


# ---------------------------------------------------------------- ruleset
@dataclass(frozen=True)
class Ruleset:
    version: str
    score_formula_version: str
    thresholds: dict[str, float]
    rules: dict[str, dict]
    domain_weights: dict[str, float]
    module_to_domain: dict[str, str]
    penalties: dict[str, Any]

    def title(self, rule_id: str, lang: str = "fr") -> str:
        meta = self.rules.get(rule_id, {})
        return (meta.get("title") or {}).get(lang) or rule_id

    def t(self, key: str) -> float:
        return float(self.thresholds[key])


def load_ruleset(path: Path | None = None) -> Ruleset:
    p = path or get_settings().ruleset_file
    doc = json.loads(Path(p).read_text(encoding="utf-8"))
    return Ruleset(
        version=doc["ruleset_version"],
        score_formula_version=doc["score_formula_version"],
        thresholds=doc["thresholds"],
        rules=doc["rules"],
        domain_weights=doc["domain_weights"],
        module_to_domain=doc["module_to_domain"],
        penalties=doc["penalties"],
    )


@lru_cache(maxsize=1)
def default_ruleset() -> Ruleset:
    return load_ruleset()


# ---------------------------------------------------------------- index des mesures
class MeasurementIndex:
    def __init__(self, measurements: Iterable[Measurement]):
        self.all = list(measurements)
        self._by_metric: dict[str, list[Measurement]] = defaultdict(list)
        for m in self.all:
            self._by_metric[m.metric].append(m)

    def get(self, metric: str, *, ok_only: bool = True) -> list[Measurement]:
        items = self._by_metric.get(metric, [])
        return [m for m in items if m.status == CollectStatus.ok] if ok_only else list(items)

    def first(self, metric: str, component: str | None = None) -> Measurement | None:
        for m in self.get(metric):
            if component is None or m.component == component:
                return m
        return None

    def value(self, metric: str, component: str | None = None, default: Any = None) -> Any:
        m = self.first(metric, component)
        return m.value if m is not None and m.value is not None else default

    def unavailable(self, metric: str) -> list[Measurement]:
        return [m for m in self._by_metric.get(metric, []) if m.status != CollectStatus.ok]

    def modules_with_data(self) -> set[str]:
        return {m.collector_id.split(".")[0] for m in self.all if m.status == CollectStatus.ok}


def evidence_of(m: Measurement, note: str | None = None) -> Evidence:
    return Evidence(metric=m.metric, observed_value=m.value, unit=m.unit, source=m.source,
                    collected_at=m.collected_at, note=note or m.quality)


# ---------------------------------------------------------------- contexte des règles
@dataclass
class RuleContext:
    idx: MeasurementIndex
    data: dict[str, dict]            # données structurées par module
    ruleset: Ruleset
    lang: str = "fr"

    def finding(self, rule_id: str, *, severity: Severity, confidence: Confidence,
                evidence: list[Evidence], component: str | None = None, description: str | None = None,
                causes: list[str] | None = None, recommendations: list[Recommendation] | None = None,
                limitations: list[str] | None = None, physical: bool = False, suffix: str | None = None) -> Finding:
        meta = self.ruleset.rules[rule_id]
        fid = f"finding.{rule_id}" + (f".{suffix}" if suffix else "")
        return Finding(
            id=fid, rule_id=rule_id, rule_version=meta["version"], module=meta["module"], component=component,
            title=self.ruleset.title(rule_id, self.lang), description=description, severity=severity,
            confidence=confidence, evidence=evidence, probable_causes=causes or [],
            recommendations=recommendations or [], limitations=limitations or [], requires_physical_test=physical,
        )


RuleFn = Callable[[RuleContext], list[Finding]]
RULES: dict[str, RuleFn] = {}


def rule(rule_id: str) -> Callable[[RuleFn], RuleFn]:
    def deco(fn: RuleFn) -> RuleFn:
        RULES[rule_id] = fn
        return fn
    return deco


def rec(priority: int, action_type: str, title: str, description: str | None = None,
        approval: bool = True, repair: str | None = None) -> Recommendation:
    return Recommendation(priority=priority, action_type=action_type, title=title, description=description,
                          requires_user_approval=approval, repair_action_id=repair)


# ---------------------------------------------------------------- évaluation
@dataclass
class EngineResult:
    findings: list[Finding]
    rule_errors: dict[str, str] = field(default_factory=dict)
    ruleset_version: str = ""


def evaluate(measurements: Iterable[Measurement], data: dict[str, dict] | None = None,
             ruleset: Ruleset | None = None, lang: str = "fr") -> EngineResult:
    # import tardif : enregistre les règles
    from . import rules as _rules  # noqa: F401

    rs = ruleset or default_ruleset()
    ctx = RuleContext(MeasurementIndex(measurements), data or {}, rs, lang)
    findings: list[Finding] = []
    errors: dict[str, str] = {}
    for rule_id, fn in RULES.items():
        if rule_id not in rs.rules:
            continue  # règle désactivée dans ce ruleset
        try:
            findings.extend(fn(ctx))
        except Exception as exc:  # noqa: BLE001 - une règle défaillante n'arrête pas le diagnostic
            errors[rule_id] = f"{type(exc).__name__}: {exc}"
    findings = correlate(findings)
    findings.sort(key=lambda f: (SEVERITY_ORDER[f.severity], f.module, f.id))
    return EngineResult(findings, errors, rs.version)


# ---------------------------------------------------------------- corrélation
_CONF_UP = {Confidence.low: Confidence.medium, Confidence.medium: Confidence.high,
            Confidence.high: Confidence.confirmed, Confidence.confirmed: Confidence.confirmed,
            Confidence.not_testable: Confidence.not_testable}


def correlate(findings: list[Finding]) -> list[Finding]:
    """Corrélations explicites. Une corrélation renforce la confiance mais n'établit
    jamais une causalité : elle est mentionnée comme telle."""
    by_rule: dict[str, list[Finding]] = defaultdict(list)
    for f in findings:
        by_rule[f.rule_id].append(f)

    def link(a: list[Finding], b: list[Finding], note: str) -> None:
        for fa in a:
            for fb in b:
                if fb.id not in fa.correlated_with:
                    fa.correlated_with.append(fb.id)
                if fa.id not in fb.correlated_with:
                    fb.correlated_with.append(fa.id)
            if note not in fa.limitations:
                fa.limitations.append(note)

    smart = by_rule["storage.smart_media_errors"] + by_rule["storage.smart_sector_issues"] + \
        by_rule["storage.smart_overall_failed"] + by_rule["storage.nvme_critical_warning"]
    io_logs = by_rule["storage.io_errors_in_logs"]
    if smart and io_logs:
        for f in io_logs:
            f.confidence = _CONF_UP[f.confidence]
        link(io_logs, smart, "Corrélation avec les indicateurs SMART : renforce l'hypothèse d'un problème "
                             "matériel de stockage, sans en apporter la preuve formelle.")

    temp = by_rule["cpu.high_temperature"]
    thr = by_rule["cpu.thermal_throttling"]
    if temp and thr:
        for f in thr:
            f.confidence = _CONF_UP[f.confidence]
        link(thr, temp, "Température élevée observée en parallèle : la limitation thermique est plus probable.")

    oom = by_rule["memory.oom_events"]
    mem = by_rule["memory.low_available"] + by_rule["memory.pressure"] + by_rule["memory.swap_heavy"]
    if oom and mem:
        link(oom, mem, "Pression mémoire observée en parallèle des arrêts OOM.")
    return findings
