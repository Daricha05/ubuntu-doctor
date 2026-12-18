"""Lecture de l'état système en direct (sans créer de session)."""
from __future__ import annotations

from fastapi import APIRouter

from ...collectors.base import CollectContext
from ...collectors.cpu import CpuCollector
from ...collectors.hardware import HardwareCollector
from ...collectors.memory import MemoryCollector
from ...collectors.network import NetworkCollector
from ...collectors.performance import PerformanceCollector
from ...collectors.power_gpu import GpuCollector, PowerCollector
from ...collectors.storage import StorageCollector
from ...collectors.system import SystemCollector
from ...collectors.thermal import ThermalCollector
from ...core.config import get_settings
from ...core.runner import which
from ...schemas.diagnostics import Profile

router = APIRouter(prefix="/system", tags=["system"])


def _ctx() -> CollectContext:
    return CollectContext(host_root=get_settings().host_root, profile=Profile.quick)


def _run(*collectors) -> dict:
    ctx = _ctx()
    res = {}
    for c in collectors:
        out = c.run(ctx)
        res[c.module.value] = {
            "status": out.status, "coverage": out.coverage, "errors": out.errors,
            "measurements": [m.model_dump(mode="json") for m in out.measurements], "data": out.data,
        }
    return res


@router.get("/overview")
def overview() -> dict:
    return _run(SystemCollector(), CpuCollector(), MemoryCollector(), ThermalCollector(), PowerCollector())


@router.get("/hardware")
def hardware() -> dict:
    return _run(HardwareCollector(), CpuCollector(), MemoryCollector(), StorageCollector(), GpuCollector(),
                PowerCollector())


@router.get("/os")
def os_info() -> dict:
    return _run(SystemCollector())


@router.get("/processes")
def processes() -> dict:
    return _run(PerformanceCollector(), CpuCollector(), MemoryCollector())


@router.get("/sensors")
def sensors() -> dict:
    return _run(ThermalCollector(), CpuCollector())


@router.get("/storage")
def storage() -> dict:
    return _run(StorageCollector())


@router.get("/network")
def network() -> dict:
    return _run(NetworkCollector())


TOOLS = {
    "smartctl": ("smartmontools", "Santé SMART des disques"),
    "nvme": ("nvme-cli", "Journaux NVMe détaillés"),
    "sensors": ("lm-sensors", "Configuration des capteurs"),
    "lspci": ("pciutils", "Inventaire PCI"),
    "lsusb": ("usbutils", "Inventaire USB"),
    "journalctl": ("systemd", "Analyse des journaux"),
    "systemctl": ("systemd", "État des services"),
    "ip": ("iproute2", "Interfaces et routes"),
    "ss": ("iproute2", "Ports en écoute"),
    "ping": ("iputils-ping", "Tests de connectivité"),
    "ufw": ("ufw", "Pare-feu"),
    "pkexec": ("pkexec", "Actions de réparation autorisées"),
}


@router.get("/live")
def live() -> dict:
    """Instantané non bloquant pour les tracés temps réel de l'interface."""
    from ...collectors.live import snapshot

    return snapshot()


@router.get("/capabilities")
def capabilities() -> dict:
    tools = [{"command": cmd, "package": pkg, "purpose": purpose, "available": which(cmd) is not None}
             for cmd, (pkg, purpose) in TOOLS.items()]
    return {"tools": tools, "missing_packages": sorted({t["package"] for t in tools if not t["available"]}),
            "helper_installed": get_settings().helper_path.exists()}
