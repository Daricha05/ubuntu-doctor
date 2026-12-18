"""Mémoire : capacité, disponibilité, swap, pression, ECC (MOD-004)."""
from __future__ import annotations

import glob

from ..schemas.common import CollectStatus, Module
from .base import CollectContext, Collector, CollectorOutput, to_int


def parse_meminfo(text: str) -> dict[str, int]:
    res: dict[str, int] = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        parts = v.split()
        if not parts:
            continue
        n = int(parts[0])
        if len(parts) > 1 and parts[1].lower() == "kb":
            n *= 1024
        res[k.strip()] = n
    return res


def parse_psi(text: str) -> dict[str, float]:
    res: dict[str, float] = {}
    for line in text.splitlines():
        kind, *fields = line.split()
        for f in fields:
            k, v = f.split("=")
            if k.startswith("avg"):
                res[f"{kind}_{k}"] = float(v)
    return res


class MemoryCollector(Collector):
    id = "memory.core"
    module = Module.memory

    def collect(self, ctx: CollectContext, out: CollectorOutput) -> None:
        raw = ctx.read("/proc/meminfo")
        src = "procfs:/proc/meminfo"
        if not raw:
            out.missing("mem_total_bytes", source=src, status=CollectStatus.unavailable)
            return
        mi = parse_meminfo(raw)
        total = mi.get("MemTotal", 0)
        avail = mi.get("MemAvailable")
        out.add("mem_total_bytes", total, unit="bytes", source=src)
        if avail is not None:
            out.add("mem_available_bytes", avail, unit="bytes", source=src)
            out.add("mem_available_pct", round(100 * avail / total, 1) if total else None, unit="%", source=src)
        out.add("mem_cached_bytes", mi.get("Cached", 0) + mi.get("Buffers", 0), unit="bytes", source=src)
        st, sf = mi.get("SwapTotal", 0), mi.get("SwapFree", 0)
        out.add("swap_total_bytes", st, unit="bytes", source=src)
        out.add("swap_used_pct", round(100 * (st - sf) / st, 1) if st else 0.0, unit="%", source=src,
                quality=None if st else "aucun swap configuré")

        psi = ctx.read("/proc/pressure/memory")
        if psi:
            p = parse_psi(psi)
            out.add("mem_psi_some_avg60", p.get("some_avg60"), unit="%", source="procfs:/proc/pressure/memory",
                    quality="part du temps où au moins une tâche attend la mémoire (60 s)")
            out.add("mem_psi_full_avg300", p.get("full_avg300"), unit="%", source="procfs:/proc/pressure/memory")
        else:
            out.missing("mem_psi_some_avg60", source="procfs:/proc/pressure/memory", status=CollectStatus.unavailable,
                        quality="PSI désactivé dans ce noyau")

        # ECC via EDAC — souvent absent sur les postes grand public : ce n'est pas une anomalie.
        mcs = glob.glob(str(ctx.path("/sys/devices/system/edac/mc/mc[0-9]*")))
        if mcs:
            ce = ue = 0
            for mc in mcs:
                ce += to_int(_r(f"{mc}/ce_count")) or 0
                ue += to_int(_r(f"{mc}/ue_count")) or 0
            out.add("mem_ecc_corrected", ce, unit="count", source="sysfs:edac")
            out.add("mem_ecc_uncorrected", ue, unit="count", source="sysfs:edac")
        else:
            out.data["ecc"] = "non exposé (EDAC absent ou mémoire non-ECC)"


def _r(p: str) -> str | None:
    try:
        with open(p) as fh:
            return fh.read().strip()
    except OSError:
        return None
