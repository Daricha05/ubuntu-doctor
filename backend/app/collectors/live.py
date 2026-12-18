"""Instantané léger pour la surveillance en temps réel (interrogé toutes les ~2 s).

Contrairement aux collecteurs de diagnostic, rien ici ne bloque : les pourcentages
CPU sont calculés depuis l'appel précédent, et les débits disque/réseau sont
dérivés côté interface à partir des compteurs cumulés et de l'horodatage.
Lecture seule, aucune commande externe.
"""
from __future__ import annotations

import os
import threading
import time

import psutil

from ..core.redact import redact_text
from .thermal import classify_chip

_lock = threading.Lock()
_primed = False


def _prime() -> None:
    global _primed
    if not _primed:
        psutil.cpu_percent(percpu=True, interval=None)
        psutil.cpu_times_percent(interval=None)
        for p in psutil.process_iter():
            try:
                p.cpu_percent(None)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        _primed = True
        time.sleep(0.2)


def _temps() -> list[dict]:
    res = []
    try:
        data = psutil.sensors_temperatures()
    except (AttributeError, OSError):
        return res
    for chip, entries in (data or {}).items():
        domain = classify_chip(chip)
        for i, e in enumerate(entries):
            if e.current is None or e.current <= 0:
                continue
            res.append({
                "chip": chip, "domain": domain, "label": e.label or f"temp{i + 1}",
                "value": round(e.current, 1),
                "high": round(e.high, 1) if e.high and e.high > 0 else None,
                "critical": round(e.critical, 1) if e.critical and e.critical > 0 else None,
            })
    return res


def _fans() -> list[dict]:
    try:
        data = psutil.sensors_fans()
    except (AttributeError, OSError):
        return []
    return [{"chip": chip, "label": e.label or chip, "rpm": e.current}
            for chip, entries in (data or {}).items() for e in entries]


def snapshot() -> dict:
    with _lock:
        _prime()
        per_core = psutil.cpu_percent(percpu=True, interval=None)
        times = psutil.cpu_times_percent(interval=None)
        procs = []
        for p in psutil.process_iter(["pid", "name", "memory_info"]):
            try:
                cpu = p.cpu_percent(None)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            mi = p.info.get("memory_info")
            procs.append({"pid": p.info["pid"], "name": redact_text(p.info.get("name") or "?"),
                          "cpu_pct": round(cpu, 1), "rss_bytes": mi.rss if mi else 0})

    vm = psutil.virtual_memory()
    sw = psutil.swap_memory()
    try:
        freq = psutil.cpu_freq()
    except (OSError, NotImplementedError, FileNotFoundError):
        freq = None
    try:
        load = os.getloadavg()
    except OSError:
        load = (0.0, 0.0, 0.0)
    dio = psutil.disk_io_counters()
    nets = psutil.net_io_counters(pernic=True) or {}
    rx = sum(n.bytes_recv for name, n in nets.items() if name != "lo")
    tx = sum(n.bytes_sent for name, n in nets.items() if name != "lo")
    try:
        root = psutil.disk_usage("/")
        root_used = round(root.percent, 1)
    except OSError:
        root_used = None
    try:
        bat = psutil.sensors_battery()
    except (AttributeError, OSError):
        bat = None
    temps = _temps()
    cpu_temps = [t["value"] for t in temps if t["domain"] == "cpu"]
    ncpu = psutil.cpu_count() or 1

    return {
        "ts": int(time.time() * 1000),
        "cpu": {
            "total_pct": round(sum(per_core) / len(per_core), 1) if per_core else None,
            "per_core_pct": [round(c, 1) for c in per_core],
            "iowait_pct": round(getattr(times, "iowait", 0.0), 1),
            "freq_mhz": round(freq.current) if freq else None,
            "freq_max_mhz": round(freq.max) if freq and freq.max else None,
            "load": [round(x, 2) for x in load],
            "load_ratio": round(load[0] / ncpu, 2),
            "threads": ncpu,
        },
        "memory": {
            "total_bytes": vm.total, "available_bytes": vm.available, "used_pct": round(vm.percent, 1),
            "cached_bytes": getattr(vm, "cached", 0) + getattr(vm, "buffers", 0),
            "swap_total_bytes": sw.total, "swap_used_pct": round(sw.percent, 1),
        },
        "disk": {"read_bytes": dio.read_bytes if dio else None, "write_bytes": dio.write_bytes if dio else None,
                 "root_used_pct": root_used},
        "network": {"rx_bytes": rx, "tx_bytes": tx},
        "thermal": {"sensors": temps, "cpu_max": max(cpu_temps) if cpu_temps else None, "fans": _fans()},
        "battery": {"percent": round(bat.percent, 1), "plugged": bat.power_plugged,
                    "secs_left": bat.secsleft if isinstance(bat.secsleft, int) and bat.secsleft > 0 else None}
        if bat else None,
        "uptime_s": int(time.time() - psutil.boot_time()),
        "process_count": len(procs),
        "top_processes": sorted(procs, key=lambda r: r["cpu_pct"], reverse=True)[:6],
    }
