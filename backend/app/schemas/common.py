from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Module(str, Enum):
    hardware = "hardware"
    cpu = "cpu"
    memory = "memory"
    storage = "storage"
    gpu = "gpu"
    thermal = "thermal"
    power = "power"
    system = "system"
    logs = "logs"
    network = "network"
    security = "security"
    performance = "performance"


class CollectStatus(str, Enum):
    ok = "ok"
    unavailable = "unavailable"
    permission_denied = "permission_denied"
    timeout = "timeout"
    error = "error"


class Measurement(StrictModel):
    """Contrat de collecte normalisé (CDC §6.1)."""

    collector_id: str
    component: str
    metric: str
    value: Any = None
    unit: str | None = None
    source: str
    collected_at: datetime = Field(default_factory=utcnow)
    status: CollectStatus = CollectStatus.ok
    quality: str | None = None
