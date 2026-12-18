"""Règles système, réseau et sécurité."""
from __future__ import annotations

from ...schemas.findings import Confidence, Finding, Severity
from ..engine import RuleContext, evidence_of, rec, rule


@rule("system.failed_units")
def failed_units(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("failed_units_count")
    if not m or not m.value:
        return []
    units = ctx.data.get("system", {}).get("failed_units", [])
    names = [u["unit"] for u in units][:10]
    recs = [rec(2, "service_restart", f"Redémarrer {u} après examen de son journal", repair="restart_failed_unit")
            for u in names[:3]]
    for r, u in zip(recs, names[:3]):
        r.repair_params = {"unit": u}
    return [ctx.finding("system.failed_units", severity=Severity.medium, confidence=Confidence.confirmed,
                        evidence=[evidence_of(m)], component="system",
                        description="Services en échec : " + ", ".join(names),
                        recommendations=recs + [rec(3, "inspect_logs", "Consulter journalctl -u <service>", approval=False)],
                        limitations=["Certains services en échec sont sans conséquence (matériel absent, service optionnel)."])]


@rule("system.reboot_required")
def reboot_required(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("reboot_required")
    if not m or m.value is not True:
        return []
    pkgs = ctx.data.get("system", {}).get("reboot_required_pkgs", [])
    return [ctx.finding("system.reboot_required", severity=Severity.low, confidence=Confidence.confirmed,
                        evidence=[evidence_of(m)], component="system",
                        description="Des mises à jour ne seront actives qu'après redémarrage" +
                                    (f" ({', '.join(pkgs[:5])})." if pkgs else "."),
                        recommendations=[rec(2, "reboot", "Redémarrer à un moment opportun", approval=True)])]


@rule("system.dpkg_issues")
def dpkg_issues(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("dpkg_audit_issues")
    if not m or not m.value:
        return []
    return [ctx.finding("system.dpkg_issues", severity=Severity.medium, confidence=Confidence.confirmed,
                        evidence=[evidence_of(m)], component="system",
                        description=f"{m.value} paquet(s) partiellement installé(s) ou configuré(s).",
                        recommendations=[rec(1, "config", "Terminer la configuration des paquets en attente",
                                             repair="dpkg_configure_pending")])]


@rule("system.slow_boot")
def slow_boot(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("boot_time_s")
    if not m or m.value is None or m.value < ctx.ruleset.t("boot_time_s_slow"):
        return []
    return [ctx.finding("system.slow_boot", severity=Severity.low, confidence=Confidence.high,
                        evidence=[evidence_of(m)], component="system",
                        description=f"Dernier démarrage en {m.value} s.",
                        recommendations=[rec(3, "inspect_boot", "Examiner systemd-analyze blame", approval=False)])]


@rule("system.not_lts")
def not_lts(ctx: RuleContext) -> list[Finding]:
    lts = ctx.idx.first("os_is_lts")
    ubu = ctx.idx.first("os_is_ubuntu")
    if not lts or not ubu or ubu.value is not True or lts.value is not False:
        return []
    return [ctx.finding("system.not_lts", severity=Severity.info, confidence=Confidence.confirmed,
                        evidence=[evidence_of(lts)], component="system",
                        description="Version intermédiaire : support plus court qu'une LTS.")]


@rule("network.no_default_route")
def no_default_route(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("net_default_route")
    if not m or m.value is not False:
        return []
    return [ctx.finding("network.no_default_route", severity=Severity.medium, confidence=Confidence.confirmed,
                        evidence=[evidence_of(m)], component="network",
                        description="Aucune passerelle par défaut : l'accès à Internet est impossible.",
                        recommendations=[rec(1, "check_connection", "Vérifier la connexion (câble, Wi-Fi, DHCP)", approval=False)])]


@rule("network.no_dns")
def no_dns(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("net_dns_servers")
    if not m or m.value != 0:
        return []
    return [ctx.finding("network.no_dns", severity=Severity.medium, confidence=Confidence.confirmed,
                        evidence=[evidence_of(m)], component="network",
                        description="Aucun serveur DNS dans /etc/resolv.conf : les noms de domaine ne seront pas résolus.")]


@rule("network.packet_loss")
def packet_loss(ctx: RuleContext) -> list[Finding]:
    th = ctx.ruleset.t("ping_loss_pct_high")
    res = []
    for m in ctx.idx.get("net_ping_loss_pct"):
        if m.value is None or m.value < th:
            continue
        target = m.component.split(":", 1)[-1]
        total = m.value >= 100
        res.append(ctx.finding(
            "network.packet_loss", severity=Severity.medium, confidence=Confidence.low if total else Confidence.high,
            evidence=[evidence_of(m)], component="network", suffix=target.replace(".", "_"),
            description=f"{m.value} % de paquets perdus vers {target}.",
            causes=["Connexion instable (Wi-Fi faible, câble)", "Saturation du lien"] +
                   (["Le réseau peut filtrer l'ICMP (ping)"] if total else []),
            limitations=[f"Mesure valable uniquement pour la cible {target}."],
        ))
    return res


@rule("network.high_latency")
def high_latency(ctx: RuleContext) -> list[Finding]:
    th = ctx.ruleset.t("ping_rtt_ms_high")
    return [ctx.finding("network.high_latency", severity=Severity.low, confidence=Confidence.medium,
                        evidence=[evidence_of(m)], component="network",
                        suffix=m.component.split(":", 1)[-1].replace(".", "_"),
                        description=f"Latence moyenne de {m.value} ms vers {m.component.split(':', 1)[-1]}.")
            for m in ctx.idx.get("net_ping_rtt_ms") if m.value is not None and m.value >= th]


@rule("security.firewall_inactive")
def firewall_inactive(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("fw_ufw_enabled")
    if not m or m.value is not False:
        return []
    public = ctx.idx.value("listening_public_count", default=0) or 0
    nft = ctx.idx.value("fw_nft_rules", default=0) or 0
    if nft > 10:
        sev, conf = Severity.info, Confidence.medium
        desc = "UFW est inactif mais des règles nftables existent : un autre pare-feu semble actif."
    else:
        sev = Severity.medium if public else Severity.low
        conf = Confidence.high
        desc = "UFW est inactif" + (f" alors que {public} service(s) écoutent sur le réseau." if public else ".")
    return [ctx.finding("security.firewall_inactive", severity=sev, confidence=conf, evidence=[evidence_of(m)],
                        component="security", description=desc,
                        recommendations=[rec(2, "config", "Activer UFW (entrées refusées par défaut)", repair="enable_ufw")],
                        limitations=["Un pare-feu matériel ou réseau peut aussi protéger la machine."])]


@rule("security.security_updates")
def security_updates(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("security_updates_pending")
    if not m or not m.value or m.value < ctx.ruleset.t("security_updates_warn"):
        return []
    return [ctx.finding("security.security_updates", severity=Severity.medium, confidence=Confidence.high,
                        evidence=[evidence_of(m)], component="security",
                        description=f"{m.value} mise(s) à jour de sécurité en attente.",
                        recommendations=[rec(1, "package", "Installer les mises à jour (Gestionnaire de mises à jour)", approval=True),
                                         rec(2, "package", "Rafraîchir l'index des paquets", repair="apt_update_index")],
                        limitations=["Calculé à partir du dernier index APT téléchargé."])]


@rule("security.updates_pending")
def updates_pending(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("updates_pending")
    sec = ctx.idx.value("security_updates_pending", default=0) or 0
    if not m or not m.value or sec:
        return []
    sev = Severity.low if m.value >= ctx.ruleset.t("updates_pending_warn") else Severity.info
    return [ctx.finding("security.updates_pending", severity=sev, confidence=Confidence.high,
                        evidence=[evidence_of(m)], component="security",
                        description=f"{m.value} mise(s) à jour disponible(s).")]


@rule("security.public_listeners")
def public_listeners(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("listening_public_count")
    if not m or not m.value:
        return []
    ports = [f"{s['proto']}/{s['port']}" for s in ctx.data.get("security", {}).get("listening", [])
             if s["scope"] != "loopback"][:15]
    return [ctx.finding("security.public_listeners", severity=Severity.info, confidence=Confidence.confirmed,
                        evidence=[evidence_of(m)], component="security",
                        description="Ports ouverts sur le réseau : " + ", ".join(ports),
                        recommendations=[rec(3, "review_services", "Vérifier que chaque service exposé est voulu", approval=False)],
                        limitations=["L'exposition réelle dépend aussi du pare-feu et du réseau."])]


@rule("security.ssh_root_login")
def ssh_root(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("ssh_permit_root_login")
    if not m or m.value != "yes":
        return []
    return [ctx.finding("security.ssh_root_login", severity=Severity.medium, confidence=Confidence.high,
                        evidence=[evidence_of(m)], component="security",
                        description="PermitRootLogin yes : le compte root peut se connecter par mot de passe via SSH.",
                        recommendations=[rec(2, "config", "Passer PermitRootLogin à prohibit-password ou no")],
                        limitations=["Vérifier aussi /etc/ssh/sshd_config.d/ qui peut surcharger la valeur."])]


@rule("security.no_auto_updates")
def no_auto_updates(ctx: RuleContext) -> list[Finding]:
    m = ctx.idx.first("unattended_upgrades_enabled")
    if not m or m.value is not False:
        return []
    return [ctx.finding("security.no_auto_updates", severity=Severity.low, confidence=Confidence.high,
                        evidence=[evidence_of(m)], component="security",
                        description="Les mises à jour de sécurité automatiques sont désactivées.")]
