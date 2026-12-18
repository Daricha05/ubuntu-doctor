"""Registre des collecteurs par module et profil."""
from __future__ import annotations

from ..schemas.common import Module
from ..schemas.diagnostics import Profile
from .base import Collector
from .cpu import CpuCollector
from .hardware import HardwareCollector
from .logs import LogsCollector
from .memory import MemoryCollector
from .network import NetworkCollector
from .performance import PerformanceCollector
from .power_gpu import GpuCollector, PowerCollector
from .security import SecurityCollector
from .storage import StorageCollector
from .system import SystemCollector
from .thermal import ThermalCollector

COLLECTORS: list[Collector] = [
    HardwareCollector(), CpuCollector(), MemoryCollector(), StorageCollector(), GpuCollector(),
    ThermalCollector(), PowerCollector(), SystemCollector(), LogsCollector(), NetworkCollector(),
    SecurityCollector(), PerformanceCollector(),
]

# Profil Quick : le réseau est limité à l'inventaire local (pas de ping).
QUICK_MODULES = {Module.hardware, Module.cpu, Module.memory, Module.storage, Module.gpu, Module.thermal,
                 Module.power, Module.system, Module.network, Module.performance}


def select(profile: Profile, modules: list[Module] | None) -> list[Collector]:
    wanted = set(modules) if modules else None
    res = []
    for c in COLLECTORS:
        if profile not in c.profiles:
            continue
        if profile == Profile.quick and c.module not in QUICK_MODULES:
            continue
        if wanted is not None and c.module not in wanted:
            # Les journaux alimentent les modules matériels : inclus si un module matériel est demandé.
            if not (c.module == Module.logs and wanted & {Module.storage, Module.cpu, Module.memory, Module.gpu,
                                                           Module.system}):
                continue
        res.append(c)
    return res
