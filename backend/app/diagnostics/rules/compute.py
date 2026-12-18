"""Règles CPU, mémoire, thermique, alimentation, GPU, performance."""
from __future__ import annotations

from ...schemas.findings import Confidence, Finding, Severity
from ..engine import RuleContext, evidence_of, rec, rule


@rule("memory.low_available")
def low_available(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("mem_available_pct")
    if not m or m.value is None or m.value >= ctx.ruleset.t("mem_available_pct_low"):
        return []
    return [ctx.finding("memory.low_available", severity=Severity.medium, confidence=Confidence.medium,
                        evidence=[evidence_of(m)], component="memory",
                        description=f"Seulement {m.value} % de mémoire disponible au moment de la collecte.",
                        causes=["Applications gourmandes ouvertes", "Mémoire installée insuffisante pour l'usage"],
                        recommendations=[rec(2, "review_processes", "Identifier les processus les plus gourmands",
                                             "Voir l'écran Performance.", approval=False)],
                        limitations=["Mesure instantanée : confirmer par la pression mémoire (PSI) ou un second diagnostic."])]


@rule("memory.pressure")
def pressure(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("mem_psi_some_avg60")
    if not m or m.value is None or m.value < ctx.ruleset.t("mem_psi_some_avg60_high"):
        return []
    return [ctx.finding("memory.pressure", severity=Severity.medium, confidence=Confidence.high,
                        evidence=[evidence_of(m)], component="memory",
                        description=f"Des tâches ont attendu la mémoire {m.value} % du temps sur la dernière minute.",
                        recommendations=[rec(2, "review_processes", "Réduire la charge mémoire ou ajouter de la RAM")])]


@rule("memory.swap_heavy")
def swap_heavy(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("swap_used_pct")
    if not m or not m.value or m.value < ctx.ruleset.t("swap_used_pct_high"):
        return []
    return [ctx.finding("memory.swap_heavy", severity=Severity.low, confidence=Confidence.medium,
                        evidence=[evidence_of(m)], component="memory",
                        description=f"Le swap est utilisé à {m.value} %.",
                        limitations=["Un swap utilisé n'est pas un problème en soi s'il n'y a pas de pression mémoire."])]


@rule("memory.ecc_errors")
def ecc_errors(ctx: RuleContext) -> list[Finding]:
    res = []
    ue = ctx.idx.first("mem_ecc_uncorrected")
    ce = ctx.idx.first("mem_ecc_corrected")
    if ue and ue.value:
        res.append(ctx.finding("memory.ecc_errors", severity=Severity.critical, confidence=Confidence.confirmed,
                               evidence=[evidence_of(ue)], component="memory", suffix="uncorrected",
                               description=f"{ue.value} erreur(s) mémoire NON corrigée(s) rapportée(s) par EDAC.",
                               recommendations=[rec(1, "memory_test", "Tester la mémoire (memtest86+ au démarrage)")],
                               physical=True))
    elif ce and ce.value:
        res.append(ctx.finding("memory.ecc_errors", severity=Severity.medium, confidence=Confidence.confirmed,
                               evidence=[evidence_of(ce)], component="memory", suffix="corrected",
                               description=f"{ce.value} erreur(s) mémoire corrigée(s) par ECC.",
                               recommendations=[rec(2, "monitor_trend", "Surveiller la progression du compteur")],
                               physical=True))
    return res


@rule("memory.oom_events")
def oom_events(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("log_pattern_count", "log:oom")
    if not m or not m.value:
        return []
    return [ctx.finding("memory.oom_events", severity=Severity.medium, confidence=Confidence.confirmed,
                        evidence=[evidence_of(m)], component="memory",
                        description=f"{m.value} événement(s) OOM (processus arrêtés faute de mémoire) dans les journaux.",
                        recommendations=[rec(2, "review_processes", "Identifier l'application concernée et sa consommation")])]


@rule("cpu.sustained_load")
def sustained_load(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("cpu_load_ratio_15m")
    if not m or m.value is None or m.value < ctx.ruleset.t("cpu_load_ratio_15m_high"):
        return []
    return [ctx.finding("cpu.sustained_load", severity=Severity.medium, confidence=Confidence.high,
                        evidence=[evidence_of(m)], component="cpu",
                        description=f"Charge moyenne sur 15 min égale à {m.value}× le nombre de threads.",
                        causes=["Processus très actif", "Attente d'entrées/sorties comptée dans la charge"],
                        recommendations=[rec(2, "review_processes", "Consulter les processus consommateurs", approval=False)])]


def _cpu_temps(ctx: RuleContext):
    for m in ctx.idx.get("temperature"):
        if m.component.startswith("cpu:") and isinstance(m.value, (int, float)):
            yield m


@rule("cpu.high_temperature")
def high_temperature(ctx: RuleContext) -> list[Finding]:
    margin = ctx.ruleset.t("cpu_temp_high_margin_c")
    fallback = ctx.ruleset.t("cpu_temp_fallback_high_c")
    worst = None
    for m in _cpu_temps(ctx):
        crit = ctx.idx.value("temperature_crit", m.component)
        mx = ctx.idx.value("temperature_max", m.component)
        limits = [x for x in (crit, mx) if isinstance(x, (int, float)) and x > 30]
        limit = (min(limits) - margin) if limits else fallback
        if m.value >= limit and (worst is None or m.value - limit > worst[2]):
            worst = (m, crit, m.value - limit, limit)
    if not worst:
        return []
    m, crit, _, limit = worst
    sev = Severity.high if crit and m.value >= crit else Severity.medium
    return [ctx.finding("cpu.high_temperature", severity=sev, confidence=Confidence.confirmed,
                        evidence=[evidence_of(m)], component=m.component,
                        description=f"{m.value} °C mesurés (seuil retenu {limit:g} °C).",
                        causes=["Refroidissement encrassé ou insuffisant", "Pâte thermique dégradée", "Charge élevée"],
                        recommendations=[rec(1, "inspect_cooling", "Vérifier ventilateurs et dissipateur",
                                             "Nettoyage de la poussière, contrôle du ventilateur.")],
                        limitations=["Mesure instantanée ; la charge au même moment est indiquée par cpu_usage_pct."],
                        physical=True)]


@rule("cpu.thermal_throttling")
def thermal_throttling(ctx: RuleContext) -> list[Finding]:
    ev, conf, sev = [], None, None
    m = ctx.idx.first("cpu_throttle_events")
    lg = ctx.idx.first("log_pattern_count", "log:thermal")
    if m and m.value:
        ev.append(evidence_of(m))
    if lg and lg.value:
        ev.append(evidence_of(lg))
    if not ev:
        return []
    if len(ev) == 2:
        sev, conf = Severity.medium, Confidence.high
    elif lg and lg.value:
        sev, conf = Severity.medium, Confidence.medium
    else:
        sev, conf = Severity.low, Confidence.medium
    return [ctx.finding("cpu.thermal_throttling", severity=sev, confidence=conf, evidence=ev, component="cpu",
                        description="Le processeur a réduit sa fréquence pour limiter sa température.",
                        causes=["Refroidissement insuffisant", "Charge processeur élevée"],
                        recommendations=[rec(1, "inspect_cooling", "Vérifier le refroidissement")],
                        limitations=["Compteur cumulé depuis le démarrage : quelques événements brefs peuvent être normaux."],
                        physical=True)]


@rule("cpu.hardware_errors")
def hardware_errors(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("log_pattern_count", "log:mce")
    if not m or not m.value:
        return []
    return [ctx.finding("cpu.hardware_errors", severity=Severity.medium, confidence=Confidence.medium,
                        evidence=[evidence_of(m)], component="cpu",
                        description=f"{m.value} message(s) « Machine Check » dans les journaux.",
                        causes=["Erreur corrigée par le matériel", "Instabilité CPU/RAM/alimentation", "Overclocking"],
                        recommendations=[rec(2, "inspect_logs", "Examiner le détail avec rasdaemon ou mcelog")],
                        limitations=["Les MCE corrigées sont parfois bénignes ; le message seul ne désigne pas le composant fautif."],
                        physical=True)]


@rule("thermal.no_sensors")
def no_sensors(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.get("sensor_count", ok_only=False)
    if not m or m[0].status.value == "ok":
        return []
    return [ctx.finding("thermal.no_sensors", severity=Severity.info, confidence=Confidence.not_testable,
                        evidence=[evidence_of(m[0])], component="thermal",
                        description="Aucun capteur de température n'est exposé : la surchauffe ne peut pas être évaluée.",
                        limitations=["Ne jamais considérer cette absence comme une température normale."],
                        recommendations=[rec(3, "install_tool", "Installer et configurer lm-sensors (sensors-detect)",
                                             approval=False)])]


@rule("power.battery_worn")
def battery_worn(ctx: RuleContext) -> list[Finding]:
    low, crit = ctx.ruleset.t("battery_health_low_pct"), ctx.ruleset.t("battery_health_critical_pct")
    res = []
    for m in ctx.idx.get("battery_health_pct"):
        if m.value is None or m.value >= low:
            continue
        ev = [evidence_of(m)]
        cyc = ctx.idx.first("battery_cycles", m.component)
        if cyc:
            ev.append(evidence_of(cyc))
        res.append(ctx.finding("power.battery_worn", severity=Severity.high if m.value < crit else Severity.medium,
                               confidence=Confidence.high, evidence=ev, component=m.component,
                               suffix=m.component.split(":")[-1],
                               description=f"La batterie ne conserve plus que {m.value} % de sa capacité d'origine.",
                               recommendations=[rec(2, "plan_replacement", "Envisager le remplacement de la batterie")],
                               limitations=["Valeurs déclarées par le firmware de la batterie, parfois imprécises."]))
    return res


@rule("gpu.no_driver")
def gpu_no_driver(ctx: RuleContext) -> list[Finding]:
    res = []
    for m in ctx.idx.get("gpu_driver", ok_only=False):
        if m.value is None and m.status.value == "unavailable":
            res.append(ctx.finding("gpu.no_driver", severity=Severity.medium, confidence=Confidence.high,
                                   evidence=[evidence_of(m)], component=m.component, suffix=m.component.split(":")[-1],
                                   description="Un périphérique graphique n'a pas de pilote noyau associé.",
                                   recommendations=[rec(2, "review_drivers", "Vérifier les pilotes proposés (ubuntu-drivers)",
                                                        "Toute installation de pilote reste une action à confirmer.")]))
    return res


@rule("gpu.errors_in_logs")
def gpu_errors(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("log_pattern_count", "log:gpu_error")
    if not m or not m.value:
        return []
    return [ctx.finding("gpu.errors_in_logs", severity=Severity.medium, confidence=Confidence.medium,
                        evidence=[evidence_of(m)], component="gpu",
                        description=f"{m.value} message(s) d'erreur GPU (blocage, réinitialisation) dans les journaux.",
                        causes=["Pilote instable ou incompatible", "Surchauffe GPU", "Défaut matériel"],
                        recommendations=[rec(2, "review_drivers", "Comparer avec une autre version de pilote")])]


@rule("performance.high_iowait")
def high_iowait(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("cpu_iowait_pct")
    if not m or m.value is None or m.value < ctx.ruleset.t("iowait_pct_high"):
        return []
    return [ctx.finding("performance.high_iowait", severity=Severity.low, confidence=Confidence.medium,
                        evidence=[evidence_of(m)], component="performance",
                        description=f"Le processeur attend les disques {m.value} % du temps.",
                        causes=["Disque lent ou saturé", "Swap actif"],
                        limitations=["Échantillon d'une seconde."])]
