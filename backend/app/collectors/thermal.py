"""Thermique et ventilateurs via hwmon / thermal zones (MOD-007)."""
from __future__ import annotations

import glob
import os
import re

from ..schemas.common import CollectStatus, Module
from .base import CollectContext, Collector, CollectorOutput, to_int

CPU_CHIPS = {"coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz-cpu"}
GPU_CHIPS = {"amdgpu", "radeon", "nouveau", "i915", "xe"}
DISK_CHIPS = {"nvme", "drivetemp"}


def classify_chip(name: str) -> str:
    if name in CPU_CHIPS:
        return "cpu"
    if name in GPU_CHIPS:
        return "gpu"
    if name in DISK_CHIPS:
        return "storage"
    if name.startswith(("acpitz", "pch_", "iwlwifi")):
        return "board"
    return "other"


def _r(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return None


class ThermalCollector(Collector):
    id = "thermal.hwmon"
    module = Module.thermal

    def collect(self, ctx: CollectContext, out: CollectorOutput) -> None:
        sensors = []
        fans = []
        for hw in sorted(glob.glob(str(ctx.path("/sys/class/hwmon/hwmon*")))):
            chip = _r(f"{hw}/name") or os.path.basename(hw)
            domain = classify_chip(chip)
            for inp in sorted(glob.glob(f"{hw}/temp*_input")):
                idx = re.search(r"temp(\d+)_input", inp).group(1)
                raw = to_int(_r(inp))
                if raw is None:
                    continue
                label = _r(f"{hw}/temp{idx}_label") or f"temp{idx}"
                comp = f"{domain}:{chip}/{label}"
                val = round(raw / 1000, 1)
                crit = to_int(_r(f"{hw}/temp{idx}_crit"))
                high = to_int(_r(f"{hw}/temp{idx}_max"))
                src = f"hwmon:{chip}"
                out.add("temperature", val, unit="degC", source=src, component=comp)
                if crit and crit > 0:
                    out.add("temperature_crit", round(crit / 1000, 1), unit="degC", source=src, component=comp,
                            quality="seuil critique déclaré par le pilote")
                if high and high > 0:
                    out.add("temperature_max", round(high / 1000, 1), unit="degC", source=src, component=comp,
                            quality="seuil haut déclaré par le pilote")
                sensors.append({"chip": chip, "domain": domain, "label": label, "value": val,
                                "crit": round(crit / 1000, 1) if crit else None,
                                "max": round(high / 1000, 1) if high else None})
            for fin in sorted(glob.glob(f"{hw}/fan*_input")):
                idx = re.search(r"fan(\d+)_input", fin).group(1)
                rpm = to_int(_r(fin))
                if rpm is None:
                    continue
                label = _r(f"{hw}/fan{idx}_label") or f"fan{idx}"
                out.add("fan_rpm", rpm, unit="RPM", source=f"hwmon:{chip}", component=f"fan:{chip}/{label}")
                fans.append({"chip": chip, "label": label, "rpm": rpm})

        # Zones thermiques ACPI (souvent présentes sur portables)
        for tz in sorted(glob.glob(str(ctx.path("/sys/class/thermal/thermal_zone*")))):
            t = to_int(_r(f"{tz}/temp"))
            kind = _r(f"{tz}/type") or os.path.basename(tz)
            if t is None or t <= 0:
                continue
            domain = "cpu" if kind in {"x86_pkg_temp", "cpu-thermal", "cpu_thermal"} else "board"
            comp = f"{domain}:zone/{kind}"
            out.add("temperature", round(t / 1000, 1), unit="degC", source=f"thermal_zone:{kind}", component=comp)
            sensors.append({"chip": "thermal_zone", "domain": domain, "label": kind, "value": round(t / 1000, 1),
                            "crit": None, "max": None})

        out.add("sensor_count", len(sensors), unit="count", source="sysfs:hwmon+thermal",
                status=CollectStatus.ok if sensors else CollectStatus.unavailable,
                quality=None if sensors else "aucun capteur de température exposé (VM, pilote manquant ou lm-sensors non configuré)")
        out.data["sensors"] = sensors
        out.data["fans"] = fans
