"""Score de santé indicatif (CDC §7.5).

S = 100 − Σ (poids_d × pénalité_d) / Σ poids des domaines évalués.
pénalité_d = min(max_domain_penalty, Σ pénalité(gravité) × facteur(confiance)).
Un domaine non évalué n'est PAS compté comme parfait : il est exclu du calcul
et signalé dans la couverture.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable

from ..schemas.diagnostics import DomainScore, HealthScore
from ..schemas.findings import Finding
from .engine import MeasurementIndex, Ruleset


def compute_score(findings: Iterable[Finding], idx: MeasurementIndex, ruleset: Ruleset) -> HealthScore:
    weights = ruleset.domain_weights
    m2d = ruleset.module_to_domain
    sev_pen = ruleset.penalties["severity"]
    conf_f = ruleset.penalties["confidence_factor"]
    cap = float(ruleset.penalties["max_domain_penalty"])

    evaluated_modules = {m.collector_id.split(".")[0] for m in idx.all if m.status.value == "ok"}
    seen_modules = {m.collector_id.split(".")[0] for m in idx.all}
    evaluated = {m2d.get(mod, "other") for mod in evaluated_modules}
    partial = {m2d.get(mod, "other") for mod in seen_modules - evaluated_modules} & evaluated

    pen: dict[str, float] = defaultdict(float)
    for f in findings:
        d = m2d.get(f.module, "other")
        pen[d] += sev_pen[f.severity.value] * conf_f[f.confidence.value]

    domains = []
    total_w = sum(weights.values())
    eval_w = 0.0
    acc = 0.0
    for d, w in weights.items():
        is_eval = d in evaluated
        p = min(cap, pen.get(d, 0.0))
        score = round(100 - p, 1) if is_eval else None
        domains.append(DomainScore(domain=d, weight=w, score=score, evaluated=is_eval, partial=d in partial,
                                   penalty=round(p, 1)))
        if is_eval:
            eval_w += w
            acc += w * p
    value = round(100 - acc / eval_w, 1) if eval_w else None
    return HealthScore(
        value=value, formula_version=ruleset.score_formula_version,
        coverage=round(eval_w / total_w, 3) if total_w else 0.0, domains=domains,
        not_evaluated=[d.domain for d in domains if not d.evaluated],
    )
