"""Configuration du moteur local Ubuntu Doctor AI.

Toutes les valeurs peuvent être surchargées par variables d'environnement
préfixées ``UDA_``. Le moteur n'écoute JAMAIS ailleurs que sur loopback.
"""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

APP_NAME = "Ubuntu Doctor AI"
APP_VERSION = "0.2.0"
API_PREFIX = "/api/v1"

_ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _default_data_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "ubuntu-doctor-ai"


def _repo_root() -> Path:
    # backend/app/core/config.py -> racine du monorepo
    return Path(__file__).resolve().parents[3]


def _default_rules_file() -> Path:
    env = os.environ.get("UDA_RULESET_FILE")
    if env:
        return Path(env)
    candidates = [
        _repo_root() / "shared" / "diagnostic-rules" / "ruleset.json",
        Path("/usr/share/ubuntu-doctor-ai/diagnostic-rules/ruleset.json"),
    ]
    for c in candidates:
        if c.exists():
            return c
    return candidates[0]


@dataclass
class Settings:
    host: str = "127.0.0.1"
    port: int = 8765
    data_dir: Path = field(default_factory=_default_data_dir)
    session_token: str = ""
    allowed_origins: tuple[str, ...] = (
        "tauri://localhost",
        "http://tauri.localhost",
        "https://tauri.localhost",
        "http://localhost:1420",
        "http://127.0.0.1:1420",
    )
    ruleset_file: Path = field(default_factory=_default_rules_file)
    collector_timeout_s: float = 15.0
    collector_max_output: int = 2_000_000  # octets
    max_request_bytes: int = 256_000
    log_window_hours: int = 24
    host_root: Path = Path("/")  # remplaçable pour les tests (faux /proc, /sys)
    helper_path: Path = Path("/usr/lib/ubuntu-doctor-ai/ubuntu-doctor-helper")
    dev_mode: bool = False

    @property
    def db_path(self) -> Path:
        return self.data_dir / "ubuntu-doctor.sqlite3"

    @property
    def reports_dir(self) -> Path:
        return self.data_dir / "reports"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.reports_dir.mkdir(parents=True, exist_ok=True, mode=0o700)


def load_settings() -> Settings:
    s = Settings()
    host = os.environ.get("UDA_HOST", s.host)
    if host not in _ALLOWED_HOSTS:
        raise RuntimeError(
            f"UDA_HOST={host!r} refusé : le moteur n'écoute que sur loopback."
        )
    s.host = host
    s.port = int(os.environ.get("UDA_PORT", s.port))
    if os.environ.get("UDA_DATA_DIR"):
        s.data_dir = Path(os.environ["UDA_DATA_DIR"])
    if os.environ.get("UDA_HOST_ROOT"):
        s.host_root = Path(os.environ["UDA_HOST_ROOT"])
    if os.environ.get("UDA_HELPER_PATH"):
        s.helper_path = Path(os.environ["UDA_HELPER_PATH"])
    s.dev_mode = os.environ.get("UDA_DEV", "0") == "1"
    extra = os.environ.get("UDA_EXTRA_ORIGINS")
    if extra:
        s.allowed_origins = s.allowed_origins + tuple(o.strip() for o in extra.split(",") if o.strip())
    # Jeton de session : fourni par l'application Tauri, sinon généré.
    s.session_token = os.environ.get("UDA_SESSION_TOKEN") or secrets.token_urlsafe(32)
    return s


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = load_settings()
    return _settings


def set_settings(s: Settings) -> None:
    """Utilisé par les tests et le point d'entrée."""
    global _settings
    _settings = s
