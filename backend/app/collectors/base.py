"""Base des collecteurs (agent système, CDC §5.2 et §6)."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..schemas.common import CollectStatus, Measurement, Module
from ..schemas.diagnostics import Profile


@dataclass
class CollectContext:
    host_root: Path = Path("/")
    profile: Profile = Profile.standard
    log_window_hours: int = 24
    network_targets: list[str] = field(default_factory=lambda: ["1.1.1.1"])
    cancelled: Any = None  # callable -> bool

    def path(self, absolute: str) -> Path:
        return self.host_root / absolute.lstrip("/")

    def read(self, absolute: str, default: str | None = None) -> str | None:
        p = self.path(absolute)
        try:
            return p.read_text(errors="replace").strip()
        except (FileNotFoundError, NotADirectoryError):
            return default
        except PermissionError:
            return default
        except OSError:
            return default

    def is_cancelled(self) -> bool:
        return bool(self.cancelled and self.cancelled())


@dataclass
class CollectorOutput:
    collector_id: str
    module: Module
    measurements: list[Measurement] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)       # vue structurée (inventaire, listes)
    errors: list[str] = field(default_factory=list)
    duration_ms: int = 0

    def add(self, metric: str, value: Any, *, unit: str | None = None, source: str,
            component: str | None = None, status: CollectStatus = CollectStatus.ok,
            quality: str | None = None) -> Measurement:
        m = Measurement(
            collector_id=self.collector_id,
            component=component or self.module.value,
            metric=metric,
            value=value,
            unit=unit,
            source=source,
            status=status,
            quality=quality,
        )
        self.measurements.append(m)
        return m

    def missing(self, metric: str, *, source: str, status: CollectStatus,
                component: str | None = None, quality: str | None = None) -> Measurement:
        return self.add(metric, None, source=source, component=component, status=status, quality=quality)

    @property
    def coverage(self) -> float:
        if not self.measurements:
            return 0.0
        ok = sum(1 for m in self.measurements if m.status == CollectStatus.ok)
        return round(ok / len(self.measurements), 3)

    @property
    def status(self) -> str:
        if not self.measurements and self.errors:
            return "failed"
        if not self.measurements:
            return "unavailable"
        cov = self.coverage
        if cov == 1.0:
            return "ok"
        if cov == 0.0:
            return "unavailable"
        return "partial"


class Collector:
    id: str = "base"
    module: Module = Module.system
    profiles: frozenset[Profile] = frozenset({Profile.quick, Profile.standard, Profile.deep})

    def collect(self, ctx: CollectContext, out: CollectorOutput) -> None:  # pragma: no cover
        raise NotImplementedError

    def run(self, ctx: CollectContext) -> CollectorOutput:
        out = CollectorOutput(collector_id=self.id, module=self.module)
        t0 = time.monotonic()
        try:
            self.collect(ctx, out)
        except Exception as exc:  # noqa: BLE001 - un collecteur ne doit jamais casser la session
            out.errors.append(f"{type(exc).__name__}: {exc}")
        out.duration_ms = int((time.monotonic() - t0) * 1000)
        return out


def to_float(v: Any) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def to_int(v: Any) -> int | None:
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None
