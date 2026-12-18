"""Performance : processus consommateurs, I/O wait (MOD-014)."""
from __future__ import annotations

import time

import psutil

from ..core.redact import redact_text
from ..schemas.common import Module
from .base import CollectContext, Collector, CollectorOutput


class PerformanceCollector(Collector):
    id = "performance.processes"
    module = Module.performance

    def collect(self, ctx: CollectContext, out: CollectorOutput) -> None:
        procs = list(psutil.process_iter(["pid", "name", "username", "memory_info"]))
        for p in procs:
            try:
                p.cpu_percent(None)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        t = psutil.cpu_times_percent(interval=1.0)
        time.sleep(0)  # l'intervalle ci-dessus sert aussi d'échantillon pour les processus
        rows = []
        for p in procs:
            try:
                cpu = p.cpu_percent(None)
                mem = p.info["memory_info"].rss if p.info.get("memory_info") else 0
                rows.append({"pid": p.info["pid"], "name": p.info["name"], "cpu_pct": round(cpu, 1),
                             "rss_bytes": mem, "own": p.info.get("username") == psutil.Process().username()})
            except (psutil.NoSuchProcess, psutil.AccessDenied, KeyError):
                continue
        out.add("process_count", len(rows), unit="count", source="psutil")
        iowait = getattr(t, "iowait", None)
        if iowait is not None:
            out.add("cpu_iowait_pct", round(iowait, 1), unit="%", source="psutil.cpu_times_percent",
                    quality="échantillon de 1 s")
        top_cpu = sorted(rows, key=lambda r: r["cpu_pct"], reverse=True)[:10]
        top_mem = sorted(rows, key=lambda r: r["rss_bytes"], reverse=True)[:10]
        for r in top_cpu + top_mem:
            r["name"] = redact_text(r["name"] or "?")
        out.data["top_cpu"] = top_cpu
        out.data["top_memory"] = top_mem
        if top_cpu:
            out.add("top_process_cpu_pct", top_cpu[0]["cpu_pct"], unit="%", source="psutil",
                    component=f"process:{top_cpu[0]['name']}", quality="peut dépasser 100 % sur plusieurs cœurs")
