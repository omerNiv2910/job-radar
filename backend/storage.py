"""Storage for the scraped jobs, the applied-jobs tracker and the settings.

Two modes:
- DATABASE_URL set (the hosted version): a Postgres database, e.g. a free Neon database.
  Everything lives in one small table, one JSON document per kind of data.
- Otherwise: JSON files in backend/data/ (handy on your own computer).
"""

import json
import os
import tempfile
import threading
from pathlib import Path

import config

_lock = threading.Lock()


# --------------------------------------------------------------------------- #
# JSON files
# --------------------------------------------------------------------------- #

def _read_file(path: Path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _write_file(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Write to a temp file and rename, so a crash never leaves half a file behind.
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


# --------------------------------------------------------------------------- #
# Postgres
# --------------------------------------------------------------------------- #

_table_ready = False


def _connect():
    global _table_ready
    import psycopg  # only needed when a database is configured

    conn = psycopg.connect(config.DATABASE_URL, connect_timeout=15)
    if not _table_ready:
        conn.execute("CREATE TABLE IF NOT EXISTS radar_store "
                     "(key text PRIMARY KEY, value jsonb NOT NULL, "
                     "updated_at timestamptz NOT NULL DEFAULT now())")
        conn.commit()
        _table_ready = True
    return conn


def _read_db(key: str, default):
    with _connect() as conn:
        row = conn.execute("SELECT value FROM radar_store WHERE key = %s", (key,)).fetchone()
    return row[0] if row else default


def _write_db(key: str, data) -> None:
    with _connect() as conn:
        conn.execute("INSERT INTO radar_store (key, value) VALUES (%s, %s::jsonb) "
                     "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()",
                     (key, json.dumps(data, ensure_ascii=False)))


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #

def _read(path: Path, default):
    return _read_db(path.stem, default) if config.DATABASE_URL else _read_file(path, default)


def _write(path: Path, data) -> None:
    if config.DATABASE_URL:
        _write_db(path.stem, data)
    else:
        _write_file(path, data)


def load_jobs() -> dict:
    """{"updated_at": iso | None, "sources": {site: {...status}}, "jobs": [...]}"""
    with _lock:
        return _read(config.JOBS_FILE, {"updated_at": None, "sources": {}, "jobs": []})


def save_jobs(payload: dict) -> None:
    with _lock:
        _write(config.JOBS_FILE, payload)


def load_applied() -> list:
    with _lock:
        return _read(config.APPLIED_FILE, [])


def save_applied(items: list) -> None:
    with _lock:
        _write(config.APPLIED_FILE, items)


def load_terms() -> list[str]:
    with _lock:
        settings = _read(config.SETTINGS_FILE, {})
    terms = settings.get("terms")
    return list(terms) if terms else list(config.DEFAULT_TERMS)


def save_terms(terms: list[str]) -> None:
    with _lock:
        settings = _read(config.SETTINGS_FILE, {})
        settings["terms"] = terms
        _write(config.SETTINGS_FILE, settings)
