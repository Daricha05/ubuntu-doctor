"""Règles stockage (SMART, NVMe, espace, journaux)."""
from __future__ import annotations

from ...schemas.findings import Confidence, Finding, Severity
from ..engine import RuleContext, evidence_of, rec, rule

BACKUP = rec(1, "backup_data", "Sauvegarder immédiatement les données importantes",
             "Les signaux observés peuvent précéder une défaillance. La sauvegarde passe avant toute autre action.",
             approval=False)

NVME_WARN_BITS = {
    0: "réserve disponible sous le seuil",
    1: "température hors limites",
    2: "fiabilité dégradée (erreurs média/internes)",
    3: "support passé en lecture seule",
    4: "sauvegarde mémoire volatile défaillante",
}


def _disk(component: str) -> str:
    return component.split(":", 1)[-1]


@rule("storage.smart_overall_failed")
def smart_overall_failed(ctx: RuleContext) -> list[Finding]:
    res = []
    for m in ctx.idx.get("smart_overall_passed"):
        if m.value is False:
            res.append(ctx.finding(
                "storage.smart_overall_failed", severity=Severity.critical, confidence=Confidence.confirmed,
                component=m.component, suffix=_disk(m.component), evidence=[evidence_of(m)],
                description=f"Le disque {_disk(m.component)} déclare lui-même un état de santé SMART en échec.",
                causes=["Usure ou défaillance interne du disque"],
                recommendations=[BACKUP, rec(2, "plan_replacement", "Prévoir le remplacement du disque",
                                            "Après sauvegarde, confirmer avec l'outil du fabricant puis remplacer.")],
            ))
    return res


@rule("storage.smart_media_errors")
def smart_media_errors(ctx: RuleContext) -> list[Finding]:
    res = []
    for metric in ("nvme_media_errors", "smart_reported_uncorrect", "smart_offline_uncorrectable"):
        for m in ctx.idx.get(metric):
            if isinstance(m.value, (int, float)) and m.value > 0:
                res.append(ctx.finding(
                    "storage.smart_media_errors", severity=Severity.high, confidence=Confidence.confirmed,
                    component=m.component, suffix=f"{_disk(m.component)}.{metric}", evidence=[evidence_of(m)],
                    description=f"{m.value} erreur(s) non corrigée(s) rapportée(s) par {_disk(m.component)} ({metric}).",
                    causes=["Cellules ou secteurs défaillants", "Usure du support"],
                    recommendations=[BACKUP, rec(2, "run_selftest", "Lancer un autotest SMART long",
                                                "smartctl -t long, puis relire le journal d'autotest.")],
                    limitations=["Les compteurs sont cumulatifs : comparer avec un diagnostic ultérieur pour "
                                 "savoir s'ils progressent."],
                ))
    return res


@rule("storage.smart_sector_issues")
def smart_sector_issues(ctx: RuleContext) -> list[Finding]:
    res = []
    by_disk: dict[str, list] = {}
    for metric in ("smart_reallocated_sectors", "smart_pending_sectors"):
        for m in ctx.idx.get(metric):
            if isinstance(m.value, (int, float)) and m.value > 0:
                by_disk.setdefault(m.component, []).append(m)
    for comp, ms in by_disk.items():
        pending = any(m.metric == "smart_pending_sectors" for m in ms)
        realloc = max((m.value for m in ms if m.metric == "smart_reallocated_sectors"), default=0)
        sev = Severity.high if pending or realloc >= 50 else Severity.medium
        res.append(ctx.finding(
            "storage.smart_sector_issues", severity=sev, confidence=Confidence.confirmed, component=comp,
            suffix=_disk(comp), evidence=[evidence_of(m) for m in ms],
            description="Le disque a remplacé ou signale des secteurs instables.",
            causes=["Dégradation de la surface (HDD) ou des cellules (SSD SATA)"],
            recommendations=[BACKUP, rec(2, "monitor_trend", "Surveiller l'évolution des compteurs",
                                        "Relancer un diagnostic dans quelques jours et comparer.")],
            limitations=["L'interprétation exacte des attributs SMART varie selon le fabricant."],
        ))
    return res


@rule("storage.nvme_critical_warning")
def nvme_critical_warning(ctx: RuleContext) -> list[Finding]:
    res = []
    for m in ctx.idx.get("nvme_critical_warning"):
        if isinstance(m.value, int) and m.value != 0:
            bits = [txt for b, txt in NVME_WARN_BITS.items() if m.value & (1 << b)]
            res.append(ctx.finding(
                "storage.nvme_critical_warning", severity=Severity.critical, confidence=Confidence.confirmed,
                component=m.component, suffix=_disk(m.component), evidence=[evidence_of(m)],
                description="Le contrôleur NVMe signale : " + ", ".join(bits or [f"code {m.value}"]) + ".",
                recommendations=[BACKUP], causes=bits,
            ))
    return res


@rule("storage.nvme_wear")
def nvme_wear(ctx: RuleContext) -> list[Finding]:
    th = ctx.ruleset.t("nvme_percentage_used_high")
    res = []
    for m in ctx.idx.get("nvme_percentage_used"):
        if isinstance(m.value, (int, float)) and m.value >= th:
            res.append(ctx.finding(
                "storage.nvme_wear", severity=Severity.high if m.value >= 100 else Severity.medium,
                confidence=Confidence.confirmed, component=m.component, suffix=_disk(m.component),
                evidence=[evidence_of(m)],
                description=f"Endurance estimée consommée : {m.value} % (valeur fournie par le SSD).",
                recommendations=[BACKUP, rec(2, "plan_replacement", "Anticiper le remplacement du SSD")],
                limitations=["100 % correspond à l'endurance garantie, pas à une panne immédiate."],
            ))
    return res


@rule("storage.disk_temperature")
def disk_temperature(ctx: RuleContext) -> list[Finding]:
    th = ctx.ruleset.t("disk_temp_high_c")
    return [
        ctx.finding("storage.disk_temperature", severity=Severity.medium, confidence=Confidence.medium,
                    component=m.component, suffix=_disk(m.component), evidence=[evidence_of(m)],
                    description=f"Température instantanée de {m.value} °C (seuil indicatif {th:g} °C).",
                    causes=["Ventilation insuffisante", "Charge d'écriture prolongée"],
                    recommendations=[rec(2, "inspect_cooling", "Vérifier la ventilation autour du disque")],
                    limitations=["Mesure ponctuelle : la durée d'exposition n'est pas connue."])
        for m in ctx.idx.get("disk_temperature") if isinstance(m.value, (int, float)) and m.value >= th
    ]


_IMPORTANT_MOUNTS = {"/", "/home", "/var", "/boot", "/boot/efi", "/tmp"}


@rule("storage.low_free_space")
def low_free_space(ctx: RuleContext) -> list[Finding]:
    low, crit = ctx.ruleset.t("fs_free_pct_low"), ctx.ruleset.t("fs_free_pct_critical")
    sizes = {f"fs:{f['mountpoint']}": f.get("total_bytes", 0)
             for f in ctx.data.get("storage", {}).get("filesystems", [])}
    res = []
    for m in ctx.idx.get("fs_free_pct"):
        mnt = m.component.split(":", 1)[-1]
        total = sizes.get(m.component, 0)
        if mnt not in _IMPORTANT_MOUNTS and total and total < 1 << 30:
            continue  # petits volumes annexes ignorés
        if m.value is None or m.value >= low:
            continue
        sev = Severity.low
        if m.value < crit:
            sev = Severity.high if mnt in ("/", "/var", "/boot", "/boot/efi") else Severity.medium
        ev = [evidence_of(m)]
        fb = ctx.idx.first("fs_free_bytes", m.component)
        if fb:
            ev.append(evidence_of(fb))
        recs = [rec(2, "review_large_files", "Identifier les fichiers volumineux",
                    "Utiliser l'analyseur d'utilisation des disques (baobab) pour repérer les dossiers lourds.")]
        if mnt in ("/", "/var"):
            recs.insert(0, rec(1, "cleanup", "Nettoyer le cache APT et les anciens journaux",
                               "Action réversible proposée dans le centre de réparation.", repair="apt_clean"))
            recs.insert(1, rec(1, "cleanup", "Réduire les journaux systemd", repair="journal_vacuum"))
        res.append(ctx.finding(
            "storage.low_free_space", severity=sev, confidence=Confidence.confirmed, component=m.component,
            suffix=mnt.strip("/").replace("/", "_") or "root", evidence=ev,
            description=f"{m.value} % d'espace libre sur {mnt}.", recommendations=recs,
        ))
    return res


@rule("storage.readonly_fs")
def readonly_fs(ctx: RuleContext) -> list[Finding]:
    res = []
    for m in ctx.idx.get("fs_readonly"):
        mnt = m.component.split(":", 1)[-1]
        if m.value is True and mnt in _IMPORTANT_MOUNTS:
            res.append(ctx.finding(
                "storage.readonly_fs", severity=Severity.high if mnt in ("/", "/home", "/var") else Severity.medium,
                confidence=Confidence.confirmed, component=m.component, suffix=mnt.strip("/") or "root",
                evidence=[evidence_of(m)],
                description=f"{mnt} est monté en lecture seule. Le noyau le fait souvent après une erreur de "
                            "système de fichiers.",
                causes=["Erreur de système de fichiers détectée par le noyau", "Montage volontaire en lecture seule"],
                recommendations=[BACKUP, rec(2, "check_fs_offline", "Vérifier le système de fichiers hors ligne",
                                            "fsck depuis un support de démarrage (hors périmètre automatique).")],
            ))
    return res


@rule("storage.smart_not_testable")
def smart_not_testable(ctx: RuleContext) -> list[Finding]:
    missing = ctx.idx.unavailable("smart_overall_passed")
    if not missing:
        return []
    disks = sorted({_disk(m.component) for m in missing})
    reasons = sorted({m.quality or m.status.value for m in missing})
    return [ctx.finding(
        "storage.smart_not_testable", severity=Severity.info, confidence=Confidence.not_testable,
        component="storage", evidence=[evidence_of(m, f"{_disk(m.component)} : {m.quality or m.status.value}") for m in missing],
        description=f"Santé SMART non lue pour : {', '.join(disks)}.",
        limitations=reasons + ["L'absence de lecture SMART ne signifie pas que le disque est sain."],
        recommendations=[rec(3, "grant_access", "Relancer avec les droits requis ou installer smartmontools",
                             approval=False)],
    )]


@rule("storage.io_errors_in_logs")
def io_errors_in_logs(ctx: RuleContext) -> list[Finding]:
    th = ctx.ruleset.t("log_io_errors_high")
    ms = [ctx.idx.first("log_pattern_count", f"log:{p}") for p in ("storage_io_error", "ata_error", "nvme_error", "fs_error")]
    ms = [m for m in ms if m and isinstance(m.value, int) and m.value > 0]
    if not ms:
        return []
    total = sum(m.value for m in ms)
    examples = ctx.data.get("logs", {}).get("examples", {})
    sample = next((v[0] for k, v in examples.items() if k in ("storage_io_error", "ata_error", "nvme_error", "fs_error") and v), None)
    return [ctx.finding(
        "storage.io_errors_in_logs", severity=Severity.medium if total >= th else Severity.low,
        confidence=Confidence.medium, component="storage", evidence=[evidence_of(m) for m in ms],
        description=f"{total} message(s) d'erreur stockage dans les journaux." + (f" Exemple : « {sample[:160]} »" if sample else ""),
        causes=["Disque ou câble défaillant", "Contrôleur ou pilote instable", "Support amovible retiré brutalement"],
        recommendations=[BACKUP, rec(2, "check_cables", "Vérifier câbles et connexions (disques SATA/USB)")],
        limitations=["Un message de journal isolé n'établit pas une panne matérielle."],
        physical=True,
    )]
