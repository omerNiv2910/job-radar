"""Tiny JSON-file store for the scraped jobs and the applied-jobs tracker."""

import json
import os
import tempfile
import threading
from pathlib import Path

import config

_lock = threading.Lock()


def _read(path: Path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Write to a temp file and rename, so a crash never leaves half a file behind.
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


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
