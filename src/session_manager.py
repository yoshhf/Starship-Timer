"""Pengelola siklus hidup sesi belajar dan statistik lokal."""

import datetime
import uuid

from config_manager import append_history, get_history, update_history_entry


def create_session(
    preset: str,
    topic: str,
    category: str,
    note: str,
    flowtime: bool,
    focus_seconds: int,
) -> dict:
    """Membuat objek sesi baru yang belum disimpan ke riwayat."""
    now = datetime.datetime.now()
    return {
        "session_id": str(uuid.uuid4()),
        "preset": preset,
        "topic": topic.strip() or "Sesi Fokus",
        "category": category.strip(),
        "note": note.strip(),
        "flowtime": flowtime,
        "planned_seconds": focus_seconds,
        "date": now.strftime("%Y-%m-%d"),
        "start_time_iso": now.isoformat(timespec="seconds"),
        "start_time_display": now.strftime("%H:%M"),
        "end_time_iso": None,
        "end_time_display": None,
        "actual_seconds": 0,
        "duration_min": 0,
        "sync_status": "pending",
    }


def finish_session(session: dict, actual_seconds: float) -> dict:
    """Mencatat waktu selesai serta durasi aktual lalu menyimpannya secara lokal."""
    now = datetime.datetime.now()
    actual_seconds = max(0.0, actual_seconds)
    duration_min = round(actual_seconds / 60, 1)

    session.update(
        {
            "end_time_iso": now.isoformat(timespec="seconds"),
            "end_time_display": now.strftime("%H:%M"),
            "actual_seconds": int(actual_seconds),
            "duration_min": duration_min,
            "sync_status": "pending",
        }
    )
    append_history(session)
    return session


def mark_synced(session_id: str) -> None:
    update_history_entry(session_id, {"sync_status": "synced"})


def mark_failed(session_id: str) -> None:
    update_history_entry(session_id, {"sync_status": "failed"})


def get_today_stats() -> dict:
    """Menghitung total menit fokus dan jumlah sesi yang selesai hari ini."""
    today = datetime.datetime.now().strftime("%Y-%m-%d")
    history = get_history()
    today_sessions = [s for s in history if s.get("date") == today]
    total_seconds = sum(s.get("actual_seconds", 0) for s in today_sessions)
    return {
        "total_minutes": round(total_seconds / 60, 1),
        "session_count": len(today_sessions),
        "sessions": list(reversed(today_sessions)),
    }


def get_pending_sessions() -> list:
    """Mengambil daftar sesi yang belum berhasil disinkronkan ke Obsidian."""
    return [
        s for s in get_history()
        if s.get("sync_status") in ("pending", "failed")
    ]
