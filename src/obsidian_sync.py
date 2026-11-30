"""Sinkronisasi sesi belajar ke file Daily Notes Obsidian secara aman."""

import datetime
import pathlib
from typing import Optional

from config_manager import get_config

TABLE_HEADER = (
    "| Waktu | Topik / Tugas | Kategori | Durasi | Catatan |\n"
    "| :--- | :--- | :--- | :--- | :--- |"
)

DAILY_NOTE_TEMPLATE = """\
---
date: {date}
tags: [daily-note, study-log]
---

# 📅 Catatan Harian - {date}

{heading}
{table_header}
"""


def _escape_md(text: str) -> str:
    """Menghindari karakter pipe dan newline agar tabel Markdown tidak rusak."""
    return str(text).replace("\n", " ").replace("|", "\\|").strip()


def _daily_note_path() -> pathlib.Path:
    cfg = get_config()
    folder = pathlib.Path(cfg["obsidian_daily_notes_path"])
    date_str = datetime.datetime.now().strftime(cfg["date_format"])
    return folder / f"{date_str}.md"


def _atomic_write(path: pathlib.Path, content: str) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def _build_row(session: dict) -> str:
    start = _escape_md(session.get("start_time_display", ""))
    end = _escape_md(session.get("end_time_display", ""))
    topic = _escape_md(session.get("topic", ""))
    cat = _escape_md(session.get("category", ""))
    dur = _escape_md(session.get("duration_min", ""))
    note = _escape_md(session.get("note", ""))
    sid = session.get("session_id", "")
    return f"| {start} - {end} | {topic} | {cat} | {dur} m | {note} | <!-- sid:{sid} -->"


def _dataview_row(session: dict) -> str:
    start = _escape_md(session.get("start_time_display", ""))
    end = _escape_md(session.get("end_time_display", ""))
    topic = _escape_md(session.get("topic", ""))
    cat = _escape_md(session.get("category", ""))
    dur = _escape_md(session.get("duration_min", ""))
    note = _escape_md(session.get("note", ""))
    sid = session.get("session_id", "")
    return (
        f"- [x] {start} - {end} | [topik:: {topic}] | "
        f"[kategori:: {cat}] | [durasi:: {dur}] | {note} <!-- sid:{sid} -->"
    )


def append_session(session: dict) -> bool:
    """Menambahkan satu sesi ke Daily Note tanpa menimpa catatan yang sudah ada."""
    cfg = get_config()
    if not cfg.get("obsidian_daily_notes_path"):
        return False

    note_path = _daily_note_path()
    heading = cfg["obsidian_heading"]
    log_fmt = cfg.get("log_format", "markdown_table")
    sid = session.get("session_id", "")
    row = _dataview_row(session) if log_fmt == "dataview_inline" else _build_row(session)

    try:
        if not note_path.exists():
            note_path.parent.mkdir(parents=True, exist_ok=True)
            date_str = datetime.datetime.now().strftime(cfg["date_format"])
            content = DAILY_NOTE_TEMPLATE.format(
                date=date_str,
                heading=heading,
                table_header=TABLE_HEADER,
            )
            _atomic_write(note_path, content + "\n" + row + "\n")
            return True

        original = note_path.read_text(encoding="utf-8")
        lines = original.splitlines(keepends=True)

        # Cegah duplikasi jika sesi sudah pernah tersinkron
        if sid and f"sid:{sid}" in original:
            return True

        heading_idx: Optional[int] = None
        for i, line in enumerate(lines):
            if heading.strip() in line:
                heading_idx = i
                break

        if heading_idx is None:
            tail = "\n" if original.endswith("\n") else "\n\n"
            new_content = original + tail + heading + "\n" + TABLE_HEADER + "\n" + row + "\n"
            _atomic_write(note_path, new_content)
            return True

        def _is_table_line(ln: str) -> bool:
            stripped = ln.strip()
            return stripped.startswith("|") or stripped.startswith("- [")

        scan = heading_idx + 1
        while scan < len(lines) and lines[scan].strip() == "":
            scan += 1

        if scan < len(lines) and _is_table_line(lines[scan]):
            table_end = heading_idx + 1
            end_scan = scan
            while end_scan < len(lines) and (
                _is_table_line(lines[end_scan]) or lines[end_scan].strip() == ""
            ):
                if _is_table_line(lines[end_scan]):
                    table_end = end_scan + 1
                end_scan += 1
            new_lines = lines[:table_end] + [row + "\n"] + lines[table_end:]
            _atomic_write(note_path, "".join(new_lines))
            return True

        insert_at = heading_idx + 1
        new_lines = (
            lines[:insert_at]
            + ["\n", TABLE_HEADER + "\n", row + "\n"]
            + lines[insert_at:]
        )
        _atomic_write(note_path, "".join(new_lines))
        return True

    except Exception as exc:
        print(f"[ObsidianSync] gagal menulis log: {exc}")
        return False


def sync_pending(sessions: list) -> dict:
    """Menyinkronkan daftar sesi yang tertunda dan mengembalikan ringkasan hasilnya."""
    synced, failed = [], []
    for s in sessions:
        ok = append_session(s)
        (synced if ok else failed).append(s.get("session_id"))
    return {"synced": synced, "failed": failed}
