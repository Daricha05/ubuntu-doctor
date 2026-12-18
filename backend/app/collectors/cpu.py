"""CPU : modèle, topologie, charge, fréquence, throttling (MOD-003)."""
from __future__ import annotations

import glob
import time

from ..schemas.common import CollectStatus, Module
from ..schemas.diagnostics import Profile
from .base import CollectContext, Collector, CollectorOutput, to_float, to_int


def parse_cpuinfo(text: str) -> dict:
    model = None
    logical = 0
    cores: set[tuple[str, str]] = set()
    phys = core = "0"
    flags: set[str] = set()
    for line in text.splitlines():
        if ":" not in line:
            continue
        k, v = (s.strip() for s in line.split(":", 1))
        if k == "processor":
            logical += 1
        elif k == "model name" and model is None:
            model = v
        elif k == "physical id":
            phys = v
        elif k == "core id":
            core = v
            cores.add((phys, core))
        elif k == "flags" and not flags:
            flags = set(v.split())
    return {"model": model, "logical": logical, "physical": len(cores) or None, "flags": flags}


def _read_stat(ctx: CollectContext) -> tuple[int, int] | None:
    raw = ctx.read("/proc/stat")
    if not raw:
        return None
    parts = raw.splitlines()[0].split()[1:]
    vals = [int(x) for x in parts]
    idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
    return sum(vals), idle


class CpuCollector(Collector):
    id = "cpu.core"
    module = Module.cpu

    def collect(self, ctx: CollectContext, out: CollectorOutput) -> None:
        info_raw = ctx.read("/proc/cpuinfo")
        if info_raw:
            info = parse_cpuinfo(info_raw)
            out.add("cpu_model", info["model"], source="procfs:/proc/cpuinfo",
                    status=CollectStatus.ok if info["model"] else CollectStatus.unavailable)
            out.add("cpu_threads", info["logical"], unit="count", source="procfs:/proc/cpuinfo")
            if info["physical"]:
                out.add("cpu_cores", info["physical"], unit="count", source="procfs:/proc/cpuinfo")
            else:
                out.missing("cpu_cores", source="procfs:/proc/cpuinfo", status=CollectStatus.unavailable,
                            quality="topologie physique non exposée")
            out.data["virtualization_flags"] = sorted(info["flags"] & {"vmx", "svm", "hypervisor"})
            logical = info["logical"] or 1
        else:
            out.missing("cpu_model", source="procfs:/proc/cpuinfo", status=CollectStatus.unavailable)
            logical = 1

        load = ctx.read("/proc/loadavg")
        if load:
            l1, l5, l15 = (float(x) for x in load.split()[:3])
            out.add("cpu_load_1m", l1, source="procfs:/proc/loadavg")
            out.add("cpu_load_5m", l5, source="procfs:/proc/loadavg")
            out.add("cpu_load_15m", l15, source="procfs:/proc/loadavg")
            out.add("cpu_load_ratio_15m", round(l15 / logical, 2), unit="ratio", source="procfs:/proc/loadavg",
                    quality="charge moyenne 15 min / threads logiques")
        else:
            out.missing("cpu_load_1m", source="procfs:/proc/loadavg", status=CollectStatus.unavailable)

        # Utilisation instantanée (fenêtre plus longue en profil deep, sans stress test)
        window = 5.0 if ctx.profile == Profile.deep else 0.5
        s1 = _read_stat(ctx)
        if s1:
            time.sleep(window)
            s2 = _read_stat(ctx)
            dt, di = s2[0] - s1[0], s2[1] - s1[1]
            usage = round(100.0 * (1 - di / dt), 1) if dt > 0 else 0.0
            out.add("cpu_usage_pct", usage, unit="%", source="procfs:/proc/stat",
                    quality=f"échantillon de {window}s")

        # Fréquences
        cur, mx = [], []
        for d in sorted(glob.glob(str(ctx.path("/sys/devices/system/cpu/cpu[0-9]*/cpufreq")))):
            c = to_int(_safe_read(f"{d}/scaling_cur_freq"))
            m = to_int(_safe_read(f"{d}/cpuinfo_max_freq"))
            if c:
                cur.append(c)
            if m:
                mx.append(m)
        if cur:
            out.add("cpu_freq_avg_mhz", round(sum(cur) / len(cur) / 1000), unit="MHz", source="sysfs:cpufreq")
        else:
            out.missing("cpu_freq_avg_mhz", source="sysfs:cpufreq", status=CollectStatus.unavailable,
                        quality="cpufreq non exposé")
        if mx:
            out.add("cpu_freq_max_mhz", round(max(mx) / 1000), unit="MHz", source="sysfs:cpufreq")

        # Compteurs de throttling thermique (Intel principalement)
        total, found = 0, False
        for f in glob.glob(str(ctx.path("/sys/devices/system/cpu/cpu[0-9]*/thermal_throttle/*_throttle_count"))):
            v = to_int(_safe_read(f))
            if v is not None:
                found = True
                total += v
        if found:
            out.add("cpu_throttle_events", total, unit="count", source="sysfs:thermal_throttle",
                    quality="cumul depuis le démarrage")
        else:
            out.missing("cpu_throttle_events", source="sysfs:thermal_throttle", status=CollectStatus.unavailable,
                        quality="compteurs de throttling non exposés par ce processeur/noyau")


def _safe_read(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return None


__all__ = ["CpuCollector", "parse_cpuinfo", "to_float"]
