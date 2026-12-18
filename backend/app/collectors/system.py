"""Ubuntu, noyau, services, paquets, démarrage (MOD-010, MOD-011)."""
from __future__ import annotations

import os
import re

from ..core.runner import run
from ..schemas.common import CollectStatus, Module
from ..schemas.diagnostics import Profile
from .base import CollectContext, Collector, CollectorOutput


def parse_os_release(text: str) -> dict[str, str]:
    res = {}
    for line in text.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            res[k.strip()] = v.strip().strip('"')
    return res


def parse_failed_units(text: str) -> list[dict[str, str]]:
    units = []
    for line in text.splitlines():
        line = line.strip().lstrip("●* ").strip()
        if not line:
            continue
        parts = line.split(None, 4)
        if len(parts) >= 4:
            units.append({"unit": parts[0], "load": parts[1], "active": parts[2], "sub": parts[3],
                          "description": parts[4] if len(parts) > 4 else ""})
    return units


def parse_boot_time(text: str) -> float | None:
    """``Startup finished in 3.1s (kernel) + 9.8s (userspace) = 12.9s`` -> 12.9"""
    m = re.search(r"=\s*(?:(\d+)min\s*)?([\d.]+)s", text)
    if not m:
        return None
    return round(int(m.group(1) or 0) * 60 + float(m.group(2)), 1)


class SystemCollector(Collector):
    id = "system.os"
    module = Module.system

    def collect(self, ctx: CollectContext, out: CollectorOutput) -> None:
        osr = parse_os_release(ctx.read("/etc/os-release") or "")
        out.add("os_name", osr.get("PRETTY_NAME"), source="file:/etc/os-release",
                status=CollectStatus.ok if osr else CollectStatus.unavailable)
        out.add("os_version_id", osr.get("VERSION_ID"), source="file:/etc/os-release")
        out.add("os_is_ubuntu", osr.get("ID") == "ubuntu" or "ubuntu" in osr.get("ID_LIKE", ""),
                unit="boolean", source="file:/etc/os-release")
        out.add("os_is_lts", "LTS" in osr.get("VERSION", ""), unit="boolean", source="file:/etc/os-release")
        u = os.uname()
        out.add("kernel_release", u.release, source="uname")
        out.add("architecture", u.machine, source="uname")
        up = ctx.read("/proc/uptime")
        if up:
            out.add("uptime_s", int(float(up.split()[0])), unit="s", source="procfs:/proc/uptime")
        out.data["os"] = {"name": osr.get("PRETTY_NAME"), "version": osr.get("VERSION_ID"),
                          "codename": osr.get("VERSION_CODENAME"), "kernel": u.release, "arch": u.machine}

        # Services systemd en échec
        fu = run(["systemctl", "list-units", "--state=failed", "--no-legend", "--plain", "--no-pager"])
        if fu.ok:
            units = parse_failed_units(fu.stdout)
            out.add("failed_units_count", len(units), unit="count", source="systemctl list-units --state=failed")
            out.data["failed_units"] = units
        else:
            out.missing("failed_units_count", source="systemctl", status=CollectStatus(fu.status.value),
                        quality=(fu.stderr or "")[:200] or "systemd indisponible (conteneur ?)")

        # Redémarrage requis après mise à jour
        rr = ctx.path("/var/run/reboot-required").exists() or ctx.path("/run/reboot-required").exists()
        out.add("reboot_required", rr, unit="boolean", source="file:/run/reboot-required")
        if rr:
            pk = ctx.read("/run/reboot-required.pkgs") or ctx.read("/var/run/reboot-required.pkgs") or ""
            out.data["reboot_required_pkgs"] = sorted(set(pk.split()))[:30]

        # Paquets dans un état incohérent
        if ctx.profile != Profile.quick:
            au = run(["dpkg", "--audit"], timeout=30)
            if au.ok:
                broken = [ln for ln in au.stdout.splitlines() if ln.strip().startswith(("The following", " "))]
                count = len([ln for ln in au.stdout.splitlines() if ln.startswith(" ")])
                out.add("dpkg_audit_issues", count, unit="count", source="dpkg --audit")
                out.data["dpkg_audit"] = au.stdout[:3000] if broken else ""
            else:
                out.missing("dpkg_audit_issues", source="dpkg --audit", status=CollectStatus(au.status.value))

            sa = run(["systemd-analyze", "time"], timeout=15)
            bt = parse_boot_time(sa.stdout) if sa.ok else None
            if bt is not None:
                out.add("boot_time_s", bt, unit="s", source="systemd-analyze time")
            else:
                out.missing("boot_time_s", source="systemd-analyze time", status=CollectStatus.unavailable,
                            quality="démarrage non terminé ou systemd indisponible")

        # Pilotes : modules noyau chargés
        mods = ctx.read("/proc/modules")
        if mods:
            names = [ln.split()[0] for ln in mods.splitlines() if ln.strip()]
            out.add("kernel_modules_count", len(names), unit="count", source="procfs:/proc/modules")
            out.data["kernel_modules"] = sorted(names)[:500]
        tainted = ctx.read("/proc/sys/kernel/tainted")
        if tainted is not None:
            out.add("kernel_tainted", int(tainted), source="procfs:/proc/sys/kernel/tainted",
                    quality="masque de bits ; non nul si module propriétaire/non signé ou erreur noyau")
