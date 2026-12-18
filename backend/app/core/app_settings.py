"""Paramètres utilisateur persistés + stockage de la clé API cloud.

La clé API n'est jamais écrite en base ni renvoyée par l'API. Elle est
stockée dans le trousseau système (python-keyring/libsecret) si disponible,
sinon dans un fichier 0600 du répertoire de données.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from ..database import repository as repo
from ..database.db import Database
from ..schemas.settings import AppSettings, AppSettingsUpdate
from .config import get_settings

_KEYRING_SERVICE = "ubuntu-doctor-ai"
_KEYRING_USER = "cloud_api_key"


def _secret_file() -> Path:
    return get_settings().data_dir / "secrets.json"


def store_api_key(key: str | None) -> None:
    try:
        import keyring  # type: ignore

        if key:
            keyring.set_password(_KEYRING_SERVICE, _KEYRING_USER, key)
        else:
            try:
                keyring.delete_password(_KEYRING_SERVICE, _KEYRING_USER)
            except Exception:  # noqa: BLE001
                pass
        return
    except Exception:  # noqa: BLE001 - repli fichier
        pass
    f = _secret_file()
    f.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if key:
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump({_KEYRING_USER: key}, fh)
    elif f.exists():
        f.unlink()


def load_api_key() -> str | None:
    env = os.environ.get("UDA_CLOUD_API_KEY")
    if env:
        return env
    try:
        import keyring  # type: ignore

        v = keyring.get_password(_KEYRING_SERVICE, _KEYRING_USER)
        if v:
            return v
    except Exception:  # noqa: BLE001
        pass
    f = _secret_file()
    if f.exists():
        try:
            return json.loads(f.read_text()).get(_KEYRING_USER)
        except (OSError, ValueError):
            return None
    return None


def get_app_settings(db: Database) -> AppSettings:
    raw = repo.get_setting(db, "app")
    s = AppSettings.model_validate(raw) if raw else AppSettings()
    s.ai.cloud_api_key_set = bool(load_api_key())
    return s


def update_app_settings(db: Database, upd: AppSettingsUpdate) -> AppSettings:
    cur = get_app_settings(db)
    data = cur.model_dump()
    for field in ("language", "theme", "audience", "ai", "privacy", "retention", "diagnostics"):
        v = getattr(upd, field)
        if v is not None:
            data[field] = v.model_dump() if hasattr(v, "model_dump") else v
    if upd.cloud_api_key is not None:
        store_api_key(upd.cloud_api_key.strip() or None)
    new = AppSettings.model_validate(data)
    new.ai.cloud_api_key_set = bool(load_api_key())
    repo.set_setting(db, "app", new.model_dump(mode="json"))
    return new
