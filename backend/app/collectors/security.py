"""Sécurité de base : pare-feu, ports en écoute, mises à jour (MOD-013).

Aucune affirmation de sécurité absolue : on rapporte des observations.
"""
from __future__ import annotations

import re

from ..core.runner import RunStatus, run
from ..schemas.common import CollectStatus, Module
from ..schemas.diagnostics import Profile
from .base import CollectContext, Collector, CollectorOutput

_LOOPBACK = ("127.", "[::1]", "::1", "localhost")


def parse_ss(text: str) -> list[dict]:
    """``ss -H -tuln`` -> liste de sockets en écoute."""
    res = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 5:
            continue
        proto, local = parts[0], parts[4]
        addr, _, port = local.rpartition(":")
        addr = addr.split("%")[0]
        scope = "loopback" if addr.startswith(_LOOPBACK) else "all" if addr in ("0.0.0.0", "*", "[::]", "::") else "specific"
        res.append({"proto": proto, "port": port, "scope": scope})
    # dédoublonnage IPv4/IPv6
    seen = set()
    uniq = []
    for s in res:
        k = (s["proto"], s["port"], s["scope"])
        if k not in seen:
            seen.add(k)
            uniq.append(s)
    return uniq


def parse_apt_simulation(text: str) -> tuple[int, int]:
    inst = [ln for ln in text.splitlines() if ln.startswith("Inst ")]
    sec = [ln for ln in inst if re.search(r"-security[ ,/\]]", ln)]
    return len(inst), len(sec)


def parse_sshd_permit_root(text: str) -> str | None:
    for line in text.splitlines():
        s = line.strip()
        if s.lower().startswith("permitrootlogin"):
            parts = s.split()
            return parts[1].lower() if len(parts) > 1 else None
    return None


class SecurityCollector(Collector):
    id = "security.baseline"
    module = Module.security
    profiles = frozenset({Profile.standard, Profile.deep})

    def collect(self, ctx: CollectContext, out: CollectorOutput) -> None:
        # Pare-feu UFW : fichier de configuration lisible sans privilège.
        ufw_conf = ctx.read("/etc/ufw/ufw.conf")
        if ufw_conf is not None:
            enabled = bool(re.search(r"^\s*ENABLED\s*=\s*yes", ufw_conf, re.M | re.I))
            out.add("fw_ufw_enabled", enabled, unit="boolean", source="file:/etc/ufw/ufw.conf",
                    quality="UFW inactif n'exclut pas un filtrage par nftables/iptables ou un pare-feu réseau")
        else:
            out.missing("fw_ufw_enabled", source="file:/etc/ufw/ufw.conf", status=CollectStatus.unavailable,
                        quality="UFW non installé")
        nft = run(["nft", "list", "ruleset"], timeout=10)
        if nft.ok:
            out.add("fw_nft_rules", nft.stdout.count("\n"), unit="count", source="nft list ruleset")
        elif nft.status != RunStatus.unavailable:
            out.missing("fw_nft_rules", source="nft list ruleset", status=CollectStatus.permission_denied,
                        quality="lecture des règles nftables réservée à root")

        # Ports en écoute
        ss = run(["ss", "-H", "-tuln"])
        if ss.ok:
            sockets = parse_ss(ss.stdout)
            public = [s for s in sockets if s["scope"] != "loopback"]
            out.add("listening_public_count", len(public), unit="count", source="ss -tuln")
            out.data["listening"] = sockets
        else:
            out.missing("listening_public_count", source="ss", status=CollectStatus(ss.status.value))

        # Mises à jour (simulation sans verrou ni écriture)
        sim = run(["apt-get", "-s", "-o", "Debug::NoLocking=1", "upgrade"], timeout=90)
        if sim.ok:
            total, sec = parse_apt_simulation(sim.stdout)
            out.add("updates_pending", total, unit="count", source="apt-get -s upgrade",
                    quality="selon le dernier 'apt update' ; index potentiellement ancien")
            out.add("security_updates_pending", sec, unit="count", source="apt-get -s upgrade")
        else:
            out.missing("updates_pending", source="apt-get -s upgrade", status=CollectStatus(sim.status.value))

        auto = ctx.read("/etc/apt/apt.conf.d/20auto-upgrades")
        if auto is not None:
            on = bool(re.search(r'Unattended-Upgrade\s+"1"', auto))
            out.add("unattended_upgrades_enabled", on, unit="boolean", source="file:/etc/apt/apt.conf.d/20auto-upgrades")
        else:
            out.missing("unattended_upgrades_enabled", source="file:/etc/apt/apt.conf.d/20auto-upgrades",
                        status=CollectStatus.unavailable)

        sshd = ctx.read("/etc/ssh/sshd_config")
        if sshd is not None:
            val = parse_sshd_permit_root(sshd)
            out.add("ssh_permit_root_login", val or "prohibit-password (défaut)", source="file:/etc/ssh/sshd_config",
                    quality="les fichiers sshd_config.d/ peuvent surcharger cette valeur")
