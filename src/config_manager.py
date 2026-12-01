"""Pengelola konfigurasi dan riwayat sesi menggunakan SQLite."""

import json
import os
import pathlib
import sqlite3
import sys
import threading
from typing import Any, Dict, List

# SQLite dipakai dari beberapa thread (timer sync & UI), jadi operasi diserialisasi.
_DB_LOCK = threading.RLock()


def _data_dir() -> pathlib.Path:
    if sys.platform == "win32":
        base = os.getenv("APPDATA", str(pathlib.Path.home()))
        return pathlib.Path(base) / "Starship-Timer"
    if sys.platform == "darwin":
        return pathlib.Path.home() / "Library" / "Application Support" / "Starship-Timer"
    cfg = os.getenv("XDG_CONFIG_HOME", str(pathlib.Path.home() / ".config"))
    return pathlib.Path(cfg) / "starship-timer"


CONFIG_DIR: pathlib.Path = _data_dir()
DB_PATH: pathlib.Path = CONFIG_DIR / "starship.db"

_LEGACY_CONFIG = CONFIG_DIR / "config.json"
_LEGACY_HISTORY = CONFIG_DIR / "history.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "obsidian_daily_notes_path": "",
    "obsidian_subfolder": "Timer",
    "obsidian_heading": "## ⏱️ Log Belajar",
    "log_format": "markdown_table",
    "date_format": "%Y-%m-%d",
    "notifications_enabled": True,
    "sound_enabled": True,
    "always_on_top": False,
    "default_preset": "Pomodoro",
    "custom_focus_min": 25,
    "custom_break_min": 5,
    "categories": ["#coding", "#kuliah", "#membaca", "#riset", "#menulis"],
}


def _open_db() -> sqlite3.Connection:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""
        CREATE TABLE IF NOT EXISTS config (
            key   TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            session_id TEXT PRIMARY KEY,
            data       TEXT NOT NULL
        )
    """)
    db.commit()
    return db


_DB: sqlite3.Connection | None = None


def _db() -> sqlite3.Connection:
    global _DB
    with _DB_LOCK:
        if _DB is None:
            _DB = _open_db()
            _migrate_json()
        return _DB


def _migrate_json() -> None:
    """Migrasi data lama dari JSON ke SQLite jika masih tersedia."""
    assert _DB is not None
    if _LEGACY_CONFIG.exists():
        try:
            data = json.loads(_LEGACY_CONFIG.read_text(encoding="utf-8"))
            for k, v in data.items():
                _DB.execute(
                    "INSERT OR IGNORE INTO config(key,value) VALUES(?,?)",
                    (k, json.dumps(v)),
                )
            _DB.commit()
            _LEGACY_CONFIG.rename(_LEGACY_CONFIG.with_suffix(".migrated"))
        except Exception:
            pass

    if _LEGACY_HISTORY.exists():
        try:
            sessions = json.loads(_LEGACY_HISTORY.read_text(encoding="utf-8"))
            for s in sessions:
                sid = s.get("session_id", "")
                if sid:
                    _DB.execute(
                        "INSERT OR IGNORE INTO sessions(session_id,data) VALUES(?,?)",
                        (sid, json.dumps(s, ensure_ascii=False)),
                    )
            _DB.commit()
            _LEGACY_HISTORY.rename(_LEGACY_HISTORY.with_suffix(".migrated"))
        except Exception:
            pass


def get_config() -> Dict[str, Any]:
    """Mengambil konfigurasi gabungan antara nilai default dan database."""
    with _DB_LOCK:
        rows = _db().execute("SELECT key, value FROM config").fetchall()
    stored = {r["key"]: json.loads(r["value"]) for r in rows}
    return {**DEFAULT_CONFIG, **stored}


def set_config(updates: Dict[str, Any]) -> None:
    """Menyimpan pembaruan konfigurasi ke SQLite."""
    with _DB_LOCK:
        db = _db()
        for k, v in updates.items():
            db.execute(
                "INSERT INTO config(key,value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (k, json.dumps(v, ensure_ascii=False)),
            )
        db.commit()


def get_history() -> List[dict]:
    """Mengambil seluruh riwayat sesi terurut dari yang paling lama."""
    with _DB_LOCK:
        rows = _db().execute("SELECT data FROM sessions ORDER BY rowid ASC").fetchall()
    result = []
    for r in rows:
        try:
            result.append(json.loads(r["data"]))
        except Exception:
            pass
    return result


def append_history(entry: dict) -> None:
    """Menambahkan atau memperbarui satu entri sesi di database."""
    sid = entry.get("session_id", "")
    if not sid:
        return
    with _DB_LOCK:
        _db().execute(
            "INSERT OR REPLACE INTO sessions(session_id,data) VALUES(?,?)",
            (sid, json.dumps(entry, ensure_ascii=False)),
        )
        _db().commit()


def update_history_entry(session_id: str, updates: dict) -> bool:
    """Memperbarui sebagian field pada entri sesi berdasarkan session_id."""
    with _DB_LOCK:
        db = _db()
        row = db.execute(
            "SELECT data FROM sessions WHERE session_id=?", (session_id,)
        ).fetchone()
        if not row:
            return False
        entry = json.loads(row["data"])
        entry.update(updates)
        db.execute(
            "UPDATE sessions SET data=? WHERE session_id=?",
            (json.dumps(entry, ensure_ascii=False), session_id),
        )
        db.commit()
    return True
