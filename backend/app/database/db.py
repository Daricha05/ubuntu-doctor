"""Accès SQLite local : connexion, migrations versionnées, rétention."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.migrate()
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = self._connect()
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def migrate(self) -> list[str]:
        applied = []
        with self.tx() as c:
            c.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)")
            done = {r["version"] for r in c.execute("SELECT version FROM schema_migrations")}
            for f in sorted(MIGRATIONS_DIR.glob("*.sql")):
                v = f.stem
                if v in done:
                    continue
                c.executescript(f.read_text(encoding="utf-8"))
                c.execute("INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)", (v, now_iso()))
                applied.append(v)
        return applied

    def query(self, sql: str, params: tuple | list = ()) -> list[sqlite3.Row]:
        with self.tx() as c:
            return list(c.execute(sql, params))

    def one(self, sql: str, params: tuple | list = ()) -> sqlite3.Row | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def apply_retention(self, metrics_days: int, sessions_days: int) -> dict[str, int]:
        now = datetime.now(timezone.utc)
        m_cut = (now - timedelta(days=metrics_days)).isoformat()
        s_cut = (now - timedelta(days=sessions_days)).isoformat()
        with self.tx() as c:
            a = c.execute("DELETE FROM metrics_history WHERE recorded_at < ?", (m_cut,)).rowcount
            b = c.execute("DELETE FROM diagnostic_sessions WHERE started_at < ?", (s_cut,)).rowcount
        return {"metrics_deleted": a, "sessions_deleted": b}


_db: Database | None = None
_db_lock = threading.Lock()


def get_db() -> Database:
    global _db
    with _db_lock:
        if _db is None:
            from ..core.config import get_settings

            s = get_settings()
            s.ensure_dirs()
            _db = Database(s.db_path)
        return _db


def reset_db(db: Database | None) -> None:
    global _db
    _db = db
