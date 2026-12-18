"""Expurgation des données personnelles (CDC §12.3, MOD-015).

Appliquée avant tout affichage de journaux, tout stockage de sortie brute
de réparation et tout envoi à un fournisseur IA.
"""
from __future__ import annotations

import getpass
import hashlib
import os
import re
import socket
from typing import Any

_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_IPV4 = re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")
_IPV6 = re.compile(r"\b(?:[0-9a-fA-F]{1,4}:){2,7}[0-9a-fA-F]{1,4}\b")
_MAC = re.compile(r"\b(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}\b")
_HOME = re.compile(r"/home/[^/\s'\"]+")
_SERIAL = re.compile(r"(?i)(serial(?:[ _]?number)?\s*[:=]\s*)\S+")
_UUID = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_SECRET = re.compile(r"(?i)\b(password|passwd|pwd|token|secret|api[_-]?key|authorization)\b(\s*[:=]\s*|\s+)\S+")

_KEEP_IPS = {"127.0.0.1", "0.0.0.0", "255.255.255.255"}


def _local_names() -> set[str]:
    names: set[str] = set()
    try:
        names.add(getpass.getuser())
    except Exception:  # noqa: BLE001
        pass
    for var in ("USER", "LOGNAME", "SUDO_USER"):
        if os.environ.get(var):
            names.add(os.environ[var])
    try:
        names.add(socket.gethostname())
    except Exception:  # noqa: BLE001
        pass
    return {n for n in names if n and len(n) >= 3 and n not in {"root", "localhost"}}


def pseudonymize(value: str, prefix: str = "host") -> str:
    digest = hashlib.sha256(value.encode()).hexdigest()[:10]
    return f"{prefix}-{digest}"


def _ip_sub(m: re.Match[str]) -> str:
    ip = m.group(0)
    if ip in _KEEP_IPS:
        return ip
    if ip.startswith(("10.", "192.168.", "172.")):
        return "<ip-privée>"
    return "<ip>"


def redact_text(text: str, extra_names: set[str] | None = None) -> str:
    if not text:
        return text
    out = _SECRET.sub(lambda m: f"{m.group(1)}{m.group(2)}<masqué>", text)
    out = _EMAIL.sub("<email>", out)
    out = _MAC.sub("<mac>", out)
    out = _UUID.sub("<uuid>", out)
    out = _IPV4.sub(_ip_sub, out)
    out = _IPV6.sub("<ipv6>", out)
    out = _HOME.sub("/home/<utilisateur>", out)
    out = _SERIAL.sub(lambda m: f"{m.group(1)}<masqué>", out)
    for name in sorted((extra_names or set()) | _local_names(), key=len, reverse=True):
        out = re.sub(rf"(?<![\w-]){re.escape(name)}(?![\w-])", "<nom>", out)
    return out


def redact_obj(obj: Any) -> Any:
    """Expurge récursivement chaînes, listes et dictionnaires."""
    if isinstance(obj, str):
        return redact_text(obj)
    if isinstance(obj, dict):
        return {k: redact_obj(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [redact_obj(v) for v in obj]
    return obj
