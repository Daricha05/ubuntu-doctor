"""Alimentation / batterie (MOD-008) et GPU (MOD-006)."""
from __future__ import annotations

import glob
import os

from ..core.runner import run
from ..schemas.common import CollectStatus, Module
from .base import CollectContext, Collector, CollectorOutput, to_int

PCI_VENDORS = {"0x8086": "Intel", "0x10de": "NVIDIA", "0x1002": "AMD", "0x1af4": "Red Hat (virtio)",
               "0x15ad": "VMware", "0x1234": "QEMU", "0x80ee": "VirtualBox"}


def _r(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return None


class PowerCollector(Collector):
    id = "power.supply"
    module = Module.power

    def collect(self, ctx: CollectContext, out: CollectorOutput) -> None:
        batteries = []
        ac_seen = False
        for ps in sorted(glob.glob(str(ctx.path("/sys/class/power_supply/*")))):
            kind = _r(f"{ps}/type")
            name = os.path.basename(ps)
            if kind == "Mains":
                ac_seen = True
                online = _r(f"{ps}/online")
                out.add("ac_online", online == "1", unit="boolean", source=f"sysfs:power_supply/{name}",
                        component="power:ac")
            elif kind == "Battery" and _r(f"{ps}/scope") != "Device":
                comp = f"battery:{name}"
                src = f"sysfs:power_supply/{name}"
                full = to_int(_r(f"{ps}/energy_full")) or to_int(_r(f"{ps}/charge_full"))
                design = to_int(_r(f"{ps}/energy_full_design")) or to_int(_r(f"{ps}/charge_full_design"))
                cap = to_int(_r(f"{ps}/capacity"))
                cycles = to_int(_r(f"{ps}/cycle_count"))
                status = _r(f"{ps}/status")
                b = {"name": name, "status": status, "capacity_pct": cap, "cycles": cycles,
                     "manufacturer": _r(f"{ps}/manufacturer"), "model": _r(f"{ps}/model_name")}
                if cap is not None:
                    out.add("battery_charge_pct", cap, unit="%", source=src, component=comp)
                if full and design:
                    health = round(100 * full / design, 1)
                    b["health_pct"] = health
                    out.add("battery_health_pct", health, unit="%", source=src, component=comp,
                            quality="capacité pleine actuelle / capacité de conception (valeurs firmware)")
                else:
                    out.missing("battery_health_pct", source=src, component=comp, status=CollectStatus.unavailable,
                                quality="capacité de conception non exposée")
                if cycles and cycles > 0:
                    out.add("battery_cycles", cycles, unit="count", source=src, component=comp)
                batteries.append(b)
        out.data["batteries"] = batteries
        out.add("battery_count", len(batteries), unit="count", source="sysfs:power_supply")
        if not ac_seen and not batteries:
            out.data["note"] = ("Aucune source d'alimentation exposée. Cela ne signifie pas une panne : "
                                "tensions et courants ne sont généralement pas mesurables par le système.")


class GpuCollector(Collector):
    id = "gpu.drm"
    module = Module.gpu

    def collect(self, ctx: CollectContext, out: CollectorOutput) -> None:
        gpus = []
        for card in sorted(glob.glob(str(ctx.path("/sys/class/drm/card[0-9]")))):
            dev = f"{card}/device"
            vendor_id = _r(f"{dev}/vendor")
            device_id = _r(f"{dev}/device")
            drv_link = f"{dev}/driver"
            driver = os.path.basename(os.readlink(drv_link)) if os.path.islink(drv_link) else None
            name = os.path.basename(card)
            g = {"card": name, "vendor": PCI_VENDORS.get(vendor_id or "", vendor_id), "device_id": device_id,
                 "driver": driver}
            out.add("gpu_driver", driver, source=f"sysfs:/sys/class/drm/{name}", component=f"gpu:{name}",
                    status=CollectStatus.ok if driver else CollectStatus.unavailable,
                    quality=None if driver else "aucun pilote lié au périphérique")
            gpus.append(g)

        # Complément lspci (noms lisibles) si disponible
        pci = run(["lspci", "-mm", "-nn"])
        if pci.ok:
            from .hardware import parse_lspci_mm

            names = [f"{d['vendor']} {d['device']}" for d in parse_lspci_mm(pci.stdout)
                     if any(k in d["class"] for k in ("VGA", "3D", "Display"))]
            out.data["pci_display_devices"] = names

        # Métriques NVIDIA si l'outil constructeur est présent
        smi = run(["nvidia-smi", "--query-gpu=name,temperature.gpu,utilization.gpu,driver_version",
                   "--format=csv,noheader,nounits"], timeout=10)
        if smi.ok:
            for i, line in enumerate(smi.stdout.strip().splitlines()):
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 4:
                    out.add("gpu_temperature", to_int(parts[1]), unit="degC", source="nvidia-smi",
                            component=f"gpu:nvidia{i}")
                    out.add("gpu_utilization_pct", to_int(parts[2]), unit="%", source="nvidia-smi",
                            component=f"gpu:nvidia{i}")

        out.add("gpu_count", len(gpus), unit="count", source="sysfs:/sys/class/drm",
                status=CollectStatus.ok if gpus else CollectStatus.unavailable,
                quality=None if gpus else "aucun périphérique DRM exposé (serveur sans affichage, VM ou conteneur)")
        out.data["gpus"] = gpus
