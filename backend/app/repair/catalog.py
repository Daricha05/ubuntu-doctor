"""Catalogue FERMÉ des actions de réparation autorisées (MOD-018, CDC §12.2).

Aucune action destructive (partitionnement, formatage, firmware) n'existe ici.
Chaque action est exécutée par le helper privilégié via Polkit, qui applique
sa propre liste blanche (défense en profondeur).
"""
from __future__ import annotations

import glob
import os
import re
from dataclasses import dataclass, field
from typing import Callable

from ..core.runner import run
from ..schemas.repair import RepairCategory

UNIT_RX = re.compile(r"^[A-Za-z0-9@._\-]{1,128}\.(service|mount|socket|timer|path)$")


class ParamError(ValueError):
    pass


@dataclass(frozen=True)
class RepairAction:
    id: str
    title: str
    category: RepairCategory
    description: str
    impacts: tuple[str, ...]
    reversible: bool
    helper_args: Callable[[dict[str, str]], list[str]]
    validate: Callable[[dict[str, str]], dict[str, str]] = lambda p: {}
    estimate: Callable[[dict[str, str]], dict[str, str]] = lambda p: {}
    post_check: Callable[[dict[str, str]], dict] = lambda p: {}
    requires_privileges: bool = True
    extra_warnings: Callable[[dict[str, str]], list[str]] = field(default=lambda p: [])


def _human(n: int) -> str:
    for unit in ("o", "Ko", "Mo", "Go"):
        if n < 1024:
            return f"{n:.0f} {unit}"
        n /= 1024
    return f"{n:.1f} To"


# ------------------------------------------------------------------ apt_clean
def _apt_cache_size(_: dict) -> dict:
    total = sum(os.path.getsize(f) for f in glob.glob("/var/cache/apt/archives/*.deb") if os.path.isfile(f))
    return {"espace_récupérable": _human(total)}


# ------------------------------------------------------------------ journal
def _validate_days(p: dict) -> dict:
    days = p.get("days", "14")
    if not days.isdigit() or not 7 <= int(days) <= 90:
        raise ParamError("days doit être un entier entre 7 et 90")
    return {"days": days}


def _journal_usage(_: dict) -> dict:
    r = run(["journalctl", "--disk-usage"], timeout=10)
    m = re.search(r"take up ([\d.]+\s*\w+)", r.stdout) if r.ok else None
    return {"taille_actuelle_des_journaux": m.group(1) if m else "inconnue"}


# ------------------------------------------------------------------ services
def _validate_unit(p: dict) -> dict:
    unit = p.get("unit", "")
    if not UNIT_RX.match(unit):
        raise ParamError("nom d'unité systemd invalide")
    r = run(["systemctl", "list-units", "--state=failed", "--no-legend", "--plain", "--no-pager"])
    failed = {ln.split()[0] for ln in r.stdout.splitlines() if ln.strip()} if r.ok else set()
    if unit not in failed:
        raise ParamError("seules les unités actuellement en échec peuvent être redémarrées")
    return {"unit": unit}


def _unit_check(p: dict) -> dict:
    r = run(["systemctl", "is-active", p["unit"]], accept_returncodes=(0, 3))
    return {"unit": p["unit"], "state": r.stdout.strip() or r.status.value}


# ------------------------------------------------------------------ ufw
def _ufw_warnings(_: dict) -> list[str]:
    r = run(["ss", "-H", "-tln"])
    if r.ok and re.search(r":22\s", r.stdout):
        return ["SSH écoute sur le port 22 : une règle 'allow OpenSSH' sera ajoutée avant l'activation "
                "pour éviter de couper un accès distant."]
    return []


def _ufw_check(_: dict) -> dict:
    try:
        conf = open("/etc/ufw/ufw.conf").read()
    except OSError:
        return {"ufw": "inconnu"}
    return {"ufw_enabled": bool(re.search(r"^\s*ENABLED\s*=\s*yes", conf, re.M | re.I))}


CATALOG: dict[str, RepairAction] = {
    a.id: a for a in [
        RepairAction(
            id="apt_clean", title="Vider le cache des paquets APT", category=RepairCategory.cleanup,
            description="Supprime les fichiers .deb déjà installés conservés dans /var/cache/apt/archives.",
            impacts=("Les paquets seront retéléchargés si une réinstallation est nécessaire.",),
            reversible=False, helper_args=lambda p: ["apt-clean"], estimate=_apt_cache_size,
            post_check=_apt_cache_size,
        ),
        RepairAction(
            id="journal_vacuum", title="Réduire l'historique des journaux systemd", category=RepairCategory.cleanup,
            description="Supprime les entrées de journal plus anciennes que le nombre de jours choisi.",
            impacts=("Les journaux antérieurs ne pourront plus être consultés.",),
            reversible=False, helper_args=lambda p: ["journal-vacuum", p["days"]], validate=_validate_days,
            estimate=_journal_usage, post_check=_journal_usage,
        ),
        RepairAction(
            id="restart_failed_unit", title="Redémarrer un service en échec", category=RepairCategory.service,
            description="Relance une unité systemd actuellement en état 'failed'.",
            impacts=("Le service redémarre ; s'il échoue à nouveau, aucun autre changement n'est effectué.",),
            reversible=True, helper_args=lambda p: ["restart-unit", p["unit"]], validate=_validate_unit,
            post_check=_unit_check,
        ),
        RepairAction(
            id="dpkg_configure_pending", title="Terminer la configuration des paquets", category=RepairCategory.config,
            description="Exécute 'dpkg --configure -a' pour finaliser les installations interrompues.",
            impacts=("Les scripts de configuration des paquets concernés seront exécutés.",),
            reversible=False, helper_args=lambda p: ["dpkg-configure"],
        ),
        RepairAction(
            id="enable_ufw", title="Activer le pare-feu UFW", category=RepairCategory.config,
            description="Active UFW avec la politique par défaut d'Ubuntu (entrées refusées, sorties autorisées).",
            impacts=("Les connexions entrantes non autorisées explicitement seront bloquées.",
                     "Retour arrière : 'sudo ufw disable'."),
            reversible=True, helper_args=lambda p: ["enable-ufw"], post_check=_ufw_check, extra_warnings=_ufw_warnings,
        ),
        RepairAction(
            id="apt_update_index", title="Rafraîchir l'index des paquets", category=RepairCategory.package,
            description="Exécute 'apt-get update' pour connaître les mises à jour disponibles. N'installe rien.",
            impacts=("Accès réseau aux dépôts configurés.",), reversible=True, helper_args=lambda p: ["apt-update"],
        ),
    ]
}
