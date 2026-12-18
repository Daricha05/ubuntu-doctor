"""Exécution sûre des outils système.

Règles (CDC §6.3) :
- jamais de shell, toujours une liste d'arguments ;
- uniquement des exécutables présents dans une liste blanche ;
- timeout, limite de sortie, environnement minimal et locale C ;
- les absences / refus de permission sont des statuts, pas des exceptions.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from enum import Enum

from .config import get_settings


class RunStatus(str, Enum):
    ok = "ok"
    unavailable = "unavailable"          # commande absente
    permission_denied = "permission_denied"
    timeout = "timeout"
    error = "error"


# Seuls ces binaires peuvent être lancés par les collecteurs.
ALLOWED_COMMANDS: frozenset[str] = frozenset(
    {
        "lsblk", "lspci", "lsusb", "lshw", "dmidecode", "smartctl", "nvme",
        "sensors", "journalctl", "dmesg", "systemctl", "systemd-analyze",
        "ip", "nmcli", "resolvectl", "ping", "ss", "ufw", "nft", "apt",
        "apt-get", "dpkg", "uname", "lscpu", "iostat", "upower", "ethtool",
        "nvidia-smi", "findmnt", "df",
    }
)


@dataclass
class RunResult:
    status: RunStatus
    stdout: str = ""
    stderr: str = ""
    returncode: int | None = None
    command: str = ""
    truncated: bool = False

    @property
    def ok(self) -> bool:
        return self.status == RunStatus.ok


class CommandNotAllowed(ValueError):
    pass


_PERM_MARKERS = (
    "permission denied", "operation not permitted", "must be root",
    "superuser", "access denied", "are you root", "requires root",
)


def which(cmd: str) -> str | None:
    return shutil.which(cmd, path="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin")


def run(args: list[str], timeout: float | None = None, max_output: int | None = None,
        accept_returncodes: tuple[int, ...] = (0,)) -> RunResult:
    if not args or not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise CommandNotAllowed("args doit être une liste non vide de chaînes")
    name = args[0]
    if "/" in name or name not in ALLOWED_COMMANDS:
        raise CommandNotAllowed(f"commande non autorisée : {name!r}")
    for a in args[1:]:
        if "\x00" in a or "\n" in a:
            raise CommandNotAllowed("argument invalide")

    settings = get_settings()
    timeout = timeout or settings.collector_timeout_s
    max_output = max_output or settings.collector_max_output
    exe = which(name)
    display = " ".join(args)
    if exe is None:
        return RunResult(RunStatus.unavailable, command=display, stderr=f"{name} introuvable")

    env = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C", "LANG": "C"}
    if "HOME" in os.environ:
        env["HOME"] = os.environ["HOME"]
    try:
        proc = subprocess.run(  # noqa: S603 - liste blanche + pas de shell
            [exe, *args[1:]],
            capture_output=True,
            timeout=timeout,
            env=env,
            stdin=subprocess.DEVNULL,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return RunResult(RunStatus.timeout, command=display, stderr=f"timeout après {timeout}s")
    except PermissionError as exc:
        return RunResult(RunStatus.permission_denied, command=display, stderr=str(exc))
    except OSError as exc:
        return RunResult(RunStatus.error, command=display, stderr=str(exc))

    out = proc.stdout[:max_output]
    truncated = len(proc.stdout) > max_output
    stdout = out.decode("utf-8", errors="replace")
    stderr = proc.stderr[:20_000].decode("utf-8", errors="replace")
    if proc.returncode in accept_returncodes:
        status = RunStatus.ok
    elif any(m in stderr.lower() for m in _PERM_MARKERS):
        status = RunStatus.permission_denied
    else:
        status = RunStatus.error
    return RunResult(status, stdout, stderr, proc.returncode, display, truncated)
