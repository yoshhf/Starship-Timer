"""Sinkronisasi sesi belajar ke Daily Notes Obsidian beserta dashboard utamanya.

Struktur folder di dalam vault (dipilih di Pengaturan):

  <vault>/Timer/Dashboard.md                 -> dashboard otomatis
  <vault>/Timer/2026/Desember/2026-12-01.md  -> daily note per tanggal

Subfolder utama (default ``Timer``) dapat diubah lewat Pengaturan.
"""

import datetime
import pathlib
import re
import time
from typing import Dict, Optional

from config_manager import get_config, get_history

DASHBOARD_NAME = "Dashboard"
DASHBOARD_FILE = f"{DASHBOARD_NAME}.md"
LEGACY_DASHBOARD_FILE = "Starship Dashboard.md"

MONTHS_ID = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]

SUMMARY_START = "<!-- starship:summary:start -->"
SUMMARY_END = "<!-- starship:summary:end -->"

LEGACY_HEADER_MARK = "| Waktu | Topik / Tugas | Kategori | Durasi | Catatan |"

TABLE_HEADER = (
    "| Mulai | Selesai | Durasi | Topik | Kategori | Catatan |\n"
    "| :--- | :--- | ---: | :--- | :--- | :--- |"
)

NAV_LINK = f"[[{DASHBOARD_NAME}|🚀 Kembali ke Dashboard]]"
LEGACY_NAV_LINK = "[[Starship Dashboard|🚀 Kembali ke Dashboard]]"

DAILY_NOTE_TEMPLATE = """\
---
date: {date}
type: daily-note
tags:
  - starship
  - study-log
---

# 📅 Catatan Harian — {date}

{summary}

{heading}

{table_header}
"""

DASHBOARD_TEMPLATE = """\
---
type: dashboard
tags:
  - starship
generated: true
---

# 🚀 Starship Dashboard

> [!info] Pusat Log Belajar
> **{days}** hari · **{total}** total fokus · **{sessions}** sesi.
> Halaman ini diperbarui otomatis oleh Starship Timer.

{body}
"""


def _escape_md(text) -> str:
    """Menghindari karakter pipe dan newline agar tabel Markdown tidak rusak."""
    return str(text).replace("\n", " ").replace("|", "\\|").strip()


def _atomic_write(path: pathlib.Path, content: str) -> None:
    """Menulis file dengan aman; retry singkat jika Obsidian sedang mengunci file."""
    tmp = path.with_suffix(".tmp")
    last_error: Optional[Exception] = None

    for attempt in range(4):
        try:
            tmp.write_text(content, encoding="utf-8")
            tmp.replace(path)
            return
        except OSError as exc:
            last_error = exc
            time.sleep(0.15 * (attempt + 1))

    # Fallback terakhir: tulis langsung tanpa file sementara.
    try:
        path.write_text(content, encoding="utf-8")
    except OSError:
        raise last_error if last_error else OSError("gagal menulis file")
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def _vault_root() -> Optional[pathlib.Path]:
    """Folder vault Obsidian yang dipilih di Pengaturan."""
    path = str(get_config().get("obsidian_daily_notes_path", "")).strip()
    return pathlib.Path(path) if path else None


def _subfolder_name(cfg: Optional[dict] = None) -> str:
    """Nama subfolder utama (default ``Timer``), dibersihkan dari path berbahaya."""
    cfg = cfg or get_config()
    raw = str(cfg.get("obsidian_subfolder", "Timer")).strip().replace("\\", "/")
    parts = [p for p in raw.split("/") if p.strip() and p not in (".", "..")]
    return "/".join(p.strip() for p in parts) or "Timer"


def _base_folder(cfg: Optional[dict] = None) -> Optional[pathlib.Path]:
    """Folder utama tempat dashboard dan subfolder tahun berada."""
    root = _vault_root()
    if root is None:
        return None
    return root / _subfolder_name(cfg)


def _folder() -> Optional[pathlib.Path]:
    """Alias lama: folder utama di dalam vault."""
    return _base_folder()


def _note_filename(date: datetime.date, cfg: dict) -> str:
    return date.strftime(cfg.get("date_format", "%Y-%m-%d"))


def _note_path(
    date: datetime.date, cfg: Optional[dict] = None
) -> Optional[pathlib.Path]:
    """Lokasi daily note: <vault>/<subfolder>/<tahun>/<Bulan>/<tanggal>.md"""
    cfg = cfg or get_config()
    base = _base_folder(cfg)
    if base is None:
        return None
    month = MONTHS_ID[date.month - 1]
    return base / f"{date.year}" / month / f"{_note_filename(date, cfg)}.md"


def _locate_note(
    date: datetime.date, cfg: Optional[dict] = None
) -> Optional[pathlib.Path]:
    """Cari daily note yang sudah ada, termasuk lokasi format lama."""
    cfg = cfg or get_config()
    base = _base_folder(cfg)
    root = _vault_root()
    if base is None or root is None:
        return None

    name = f"{_note_filename(date, cfg)}.md"
    candidates = [
        base / f"{date.year}" / MONTHS_ID[date.month - 1] / name,
        base / name,
        root / name,
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _date_from_session(session: dict) -> datetime.date:
    raw = str(session.get("date", "")).strip()
    try:
        return datetime.date.fromisoformat(raw)
    except ValueError:
        return datetime.date.today()


def _stats_for(date_iso: str) -> Dict[str, float]:
    """Total detik dan jumlah sesi untuk satu tanggal dari riwayat lokal."""
    sessions = [s for s in get_history() if s.get("date") == date_iso]
    total_seconds = sum(int(s.get("actual_seconds", 0) or 0) for s in sessions)
    return {
        "count": len(sessions),
        "total_seconds": total_seconds,
        "total_minutes": total_seconds / 60,
    }


def _fmt_duration(seconds: float) -> str:
    minutes = int(round(seconds / 60))
    if minutes < 60:
        return f"{minutes} m"
    hours, rest = divmod(minutes, 60)
    return f"{hours} j {rest} m" if rest else f"{hours} j"


def _summary_block(date_iso: str) -> str:
    stats = _stats_for(date_iso)
    count = int(stats["count"])
    average = _fmt_duration(stats["total_seconds"] / count) if count else "–"
    return (
        f"{SUMMARY_START}\n"
        "> [!abstract] Ringkasan Fokus\n"
        f"> - **Total fokus:** {_fmt_duration(stats['total_seconds'])}\n"
        f"> - **Sesi:** {count}\n"
        f"> - **Rata-rata:** {average}\n"
        f"{SUMMARY_END}"
    )


def _build_row(session: dict) -> str:
    start = _escape_md(session.get("start_time_display", ""))
    end = _escape_md(session.get("end_time_display", ""))
    dur = _escape_md(session.get("duration_min", ""))
    topic = _escape_md(session.get("topic", ""))
    cat = _escape_md(session.get("category", ""))
    note = _escape_md(session.get("note", ""))
    sid = session.get("session_id", "")
    return (
        f"| {start} | {end} | {dur} m | {topic} | {cat} | {note} | "
        f"<!-- sid:{sid} -->"
    )


def _dataview_row(session: dict) -> str:
    start = _escape_md(session.get("start_time_display", ""))
    end = _escape_md(session.get("end_time_display", ""))
    topic = _escape_md(session.get("topic", ""))
    cat = _escape_md(session.get("category", ""))
    dur = _escape_md(session.get("duration_min", ""))
    note = _escape_md(session.get("note", ""))
    sid = session.get("session_id", "")
    return (
        f"- [x] {start} – {end} | [topik:: {topic}] | "
        f"[kategori:: {cat}] | [durasi:: {dur}] | {note} <!-- sid:{sid} -->"
    )


def _is_table_line(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith("|") or stripped.startswith("- [")


def _split_row_cells(line: str) -> list[str]:
    """Memisahkan sel tabel tanpa memecah pipe yang di-escape (\\|)."""
    stripped = line.strip()
    match = re.search(r"<!--\s*sid:(.*?)\s*-->\s*$", stripped)
    sid_part = ""
    if match:
        sid_part = f" <!-- sid:{match.group(1).strip()} -->"
        stripped = stripped[: match.start()].rstrip()

    body = stripped
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    cells = [c.strip() for c in re.split(r"(?<!\\)\|", body)]
    return cells


def _looks_legacy_row(line: str) -> bool:
    if not line.strip().startswith("|"):
        return False
    cells = _split_row_cells(line)
    return len(cells) == 5 and bool(
        re.match(r"^\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}$", cells[0])
    )


def _convert_legacy_row(line: str) -> str:
    """Mengubah baris format lama (5 kolom) menjadi format baru (6 kolom)."""
    cells = _split_row_cells(line)
    if len(cells) != 5:
        return line

    sid_part = ""
    match = re.search(r"<!--\s*sid:(.*?)\s*-->\s*$", line.strip())
    if match:
        sid_part = f" <!-- sid:{match.group(1).strip()} -->"

    time_range, topic, category, duration, note = cells
    times = re.split(r"\s*-\s*", time_range.strip(), maxsplit=1)
    start = times[0].strip()
    end = times[1].strip() if len(times) > 1 else ""
    duration = re.sub(r"\s*m$", "", duration.strip()).strip()
    return (
        f"| {start} | {end} | {duration} m | {topic.strip()} | "
        f"{category.strip()} | {note.strip()} |{sid_part}\n"
    )


def _migrate_legacy_note(content: str) -> str:
    """Mengubah tabel format lama ke format baru tanpa menghapus konten lain."""
    lines = content.splitlines(keepends=True)
    out = []
    migrated = False
    i = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith("| Waktu |"):
            out.append(TABLE_HEADER + "\n")
            migrated = True
            i += 1
            while i < len(lines) and (
                lines[i].strip().startswith("| :---") or lines[i].strip() == ""
            ):
                i += 1
            continue

        if stripped.startswith("|") and _looks_legacy_row(line):
            out.append(_convert_legacy_row(line))
            migrated = True
            i += 1
            continue

        out.append(line)
        i += 1

    result = "".join(out)
    if migrated and NAV_LINK not in result:
        result = result.rstrip("\n") + "\n\n" + NAV_LINK + "\n"
    return result


def _update_summary(content: str, date_iso: str, heading: str) -> str:
    """Memperbarui blok ringkasan; menyisipkannya jika catatan lama belum punya."""
    block = _summary_block(date_iso)
    if SUMMARY_START in content and SUMMARY_END in content:
        return re.sub(
            re.escape(SUMMARY_START) + r".*?" + re.escape(SUMMARY_END),
            block,
            content,
            flags=re.DOTALL,
        )

    lines = content.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.lstrip().startswith("#") and heading.strip() in line:
            prefix = "".join(lines[:i])
            if prefix and not prefix.endswith("\n\n"):
                prefix = prefix.rstrip("\n") + "\n\n"
            return prefix + block + "\n\n" + "".join(lines[i:])

    # Tidak ada heading log: sisipkan di akhir agar konten lama tetap utuh.
    if not content.strip():
        return block + "\n\n"
    return content.rstrip("\n") + "\n\n" + block + "\n\n"


def _append_row_to_note(content: str, heading: str, row: str) -> str:
    lines = content.splitlines(keepends=True)

    heading_idx: Optional[int] = None
    for i, line in enumerate(lines):
        if heading.strip() in line:
            heading_idx = i
            break

    if heading_idx is None:
        tail = "\n" if content.endswith("\n") else "\n\n"
        return content + tail + heading + "\n" + TABLE_HEADER + "\n" + row + "\n"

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
        return "".join(lines[:table_end] + [row + "\n"] + lines[table_end:])

    insert_at = heading_idx + 1
    return "".join(
        lines[:insert_at]
        + ["\n", TABLE_HEADER + "\n", row + "\n", "\n"]
        + lines[insert_at:]
    )


def append_session(session: dict) -> bool:
    """Menambahkan satu sesi ke Daily Note tanpa menimpa catatan yang sudah ada."""
    cfg = get_config()
    base = _base_folder(cfg)
    if base is None:
        return False

    session_date = _date_from_session(session)
    date_iso = session_date.isoformat()
    note_path = _locate_note(session_date, cfg) or _note_path(session_date, cfg)
    if note_path is None:
        return False
    heading = cfg.get("obsidian_heading", "## ⏱️ Log Belajar")
    log_fmt = cfg.get("log_format", "markdown_table")
    sid = session.get("session_id", "")
    row = _dataview_row(session) if log_fmt == "dataview_inline" else _build_row(session)

    try:
        if not note_path.exists():
            note_path.parent.mkdir(parents=True, exist_ok=True)
            content = DAILY_NOTE_TEMPLATE.format(
                date=date_iso,
                summary=_summary_block(date_iso),
                heading=heading,
                table_header=TABLE_HEADER,
            )
            _atomic_write(note_path, content + row + "\n\n" + NAV_LINK + "\n")
            _rebuild_dashboard()
            return True

        original = note_path.read_text(encoding="utf-8")

        # Cegah duplikasi jika sesi sudah pernah tersinkron.
        if sid and f"sid:{sid}" in original:
            updated = _update_nav_link(_migrate_legacy_note(original))
            updated = _update_summary(updated, date_iso, heading)
            if updated != original:
                _atomic_write(note_path, updated)
            _rebuild_dashboard()
            return True

        content = _update_nav_link(_migrate_legacy_note(original))
        content = _update_summary(content, date_iso, heading)
        content = _append_row_to_note(content, heading, row)
        _atomic_write(note_path, content)
        _rebuild_dashboard()
        return True

    except Exception as exc:
        print(f"[ObsidianSync] gagal menulis log: {exc}")
        return False


def _note_date(content: str, path: pathlib.Path, cfg: dict) -> Optional[datetime.date]:
    """Menentukan tanggal sebuah daily note dari frontmatter atau nama file."""
    match = re.search(r"^date:\s*([0-9]{4}-[0-9]{2}-[0-9]{2})", content, re.MULTILINE)
    if match:
        try:
            return datetime.date.fromisoformat(match.group(1))
        except ValueError:
            pass
    try:
        return datetime.datetime.strptime(
            path.stem, cfg.get("date_format", "%Y-%m-%d")
        ).date()
    except ValueError:
        return None


def _note_date_iso(content: str, path: pathlib.Path) -> Optional[str]:
    """Kompatibilitas: ISO date dari frontmatter atau nama file."""
    day = _note_date(content, path, get_config())
    return day.isoformat() if day else None


def _is_daily_note(content: str, cfg: dict) -> bool:
    """Hanya note buatan Starship Timer yang boleh dipindahkan otomatis."""
    heading = str(cfg.get("obsidian_heading", "")).strip()
    marks = [SUMMARY_START, LEGACY_HEADER_MARK, TABLE_HEADER]
    if heading:
        marks.append(heading)
    if any(mark in content for mark in marks):
        return True
    # Frontmatter template: tags berisi "starship".
    return bool(re.search(r"^\s*-\s*starship\s*$", content, re.MULTILINE))


def _update_nav_link(content: str) -> str:
    """Memperbarui link balik lama ke nama dashboard yang baru."""
    if LEGACY_NAV_LINK in content:
        content = content.replace(LEGACY_NAV_LINK, NAV_LINK)
    if NAV_LINK not in content:
        content = content.rstrip("\n") + "\n\n" + NAV_LINK + "\n"
    return content


def _merge_note_rows(source: str, target: str, date_iso: str, heading: str) -> str:
    """Menggabungkan baris sesi dari note sumber ke note tujuan tanpa duplikat."""
    merged = target
    for line in source.splitlines():
        match = re.search(r"<!--\s*sid:(.*?)\s*-->", line)
        if not match:
            continue
        sid = match.group(1).strip()
        if f"sid:{sid}" in merged:
            continue
        merged = _append_row_to_note(merged, heading, line.strip())
    return _update_summary(merged, date_iso, heading)


def _dismiss_legacy_dashboard(folder: pathlib.Path) -> None:
    """Menghapus dashboard lama yang dibuat otomatis dan sudah digantikan."""
    path = folder / LEGACY_DASHBOARD_FILE
    if not path.is_file():
        return
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return
    if "type: dashboard" in content and "generated: true" in content:
        try:
            path.unlink()
        except OSError:
            pass


def migrate_notes() -> int:
    """Merapikan catatan lama ke struktur tahun/bulan dan format terbaru.

    Mengembalikan jumlah file yang dipindahkan atau diperbarui.
    """
    cfg = get_config()
    root = _vault_root()
    if root is None or not root.is_dir():
        return 0

    base = _base_folder(cfg)
    if base is None:
        return 0
    base.mkdir(parents=True, exist_ok=True)

    heading = cfg.get("obsidian_heading", "## ⏱️ Log Belajar")
    candidates = sorted(root.glob("*.md")) + sorted(base.rglob("*.md"))

    migrated = 0
    seen: set[str] = set()
    for path in candidates:
        if not path.is_file():
            continue
        key = str(path.resolve()).lower()
        if key in seen:
            continue
        seen.add(key)
        if path.name in (DASHBOARD_FILE, LEGACY_DASHBOARD_FILE):
            continue

        try:
            content = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if not _is_daily_note(content, cfg):
            continue

        day = _note_date(content, path, cfg)
        if day is None:
            continue

        try:
            updated = _update_nav_link(_migrate_legacy_note(content))
            updated = _update_summary(updated, day.isoformat(), heading)

            target = _note_path(day, cfg)
            if target is None:
                continue

            if path.resolve() != target.resolve():
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists():
                    merged = _merge_note_rows(
                        updated,
                        target.read_text(encoding="utf-8"),
                        day.isoformat(),
                        heading,
                    )
                    _atomic_write(target, merged)
                else:
                    _atomic_write(target, updated)
                try:
                    path.unlink()
                except OSError as exc:
                    print(f"[ObsidianSync] gagal menghapus {path.name}: {exc}")
                migrated += 1
            elif updated != content:
                _atomic_write(path, updated)
                migrated += 1
        except Exception as exc:
            print(f"[ObsidianSync] gagal migrasi {path.name}: {exc}")

    _dismiss_legacy_dashboard(root)
    _dismiss_legacy_dashboard(base)
    _rebuild_dashboard()
    return migrated


def rebuild_dashboard() -> bool:
    """Membuat ulang dashboard utama berisi link ke seluruh daily note."""
    return _rebuild_dashboard()


def _dashboard_body(
    by_date: Dict[str, Dict[str, float]], cfg: dict
) -> tuple[str, int, int, int]:
    """Menyusun isi dashboard dikelompokkan per tahun dan bulan.

    Mengembalikan (markdown, jumlah hari, total detik, total sesi).
    """
    groups: Dict[tuple[int, int], list[str]] = {}
    days = 0
    total_seconds = 0
    total_sessions = 0

    for date_iso in sorted(by_date, reverse=True):
        try:
            day = datetime.date.fromisoformat(date_iso)
        except ValueError:
            continue
        note = _locate_note(day, cfg)
        if note is None:
            continue

        stats = by_date[date_iso]
        days += 1
        total_seconds += stats["seconds"]
        total_sessions += int(stats["count"])
        link_name = _note_filename(day, cfg)
        groups.setdefault((day.year, day.month), []).append(
            f"| [[{link_name}]] | {_fmt_duration(stats['seconds'])} "
            f"| {int(stats['count'])} |"
        )

    if not groups:
        return "## 📅 Catatan Harian\n\n_Belum ada sesi._", 0, 0, 0

    blocks: list[str] = []
    for year in sorted({y for y, _ in groups}, reverse=True):
        blocks.append(f"## 📅 {year}")
        blocks.append("")
        months = sorted({m for y, m in groups if y == year}, reverse=True)
        for month in months:
            blocks.append(f"### {MONTHS_ID[month - 1]}")
            blocks.append("| Tanggal | Total Fokus | Sesi |")
            blocks.append("| :--- | ---: | ---: |")
            blocks.extend(groups[(year, month)])
            blocks.append("")
    return "\n".join(blocks).rstrip(), days, total_seconds, total_sessions


def _rebuild_dashboard() -> bool:
    cfg = get_config()
    folder = _base_folder(cfg)
    if folder is None:
        return False

    by_date: Dict[str, Dict[str, float]] = {}
    for session in get_history():
        date_iso = str(session.get("date", "")).strip()
        if not date_iso:
            continue
        agg = by_date.setdefault(date_iso, {"seconds": 0, "count": 0})
        agg["seconds"] += int(session.get("actual_seconds", 0) or 0)
        agg["count"] += 1

    body, days, total_seconds, total_sessions = _dashboard_body(by_date, cfg)

    content = DASHBOARD_TEMPLATE.format(
        days=days,
        total=_fmt_duration(total_seconds),
        sessions=total_sessions,
        body=body,
    )

    try:
        folder.mkdir(parents=True, exist_ok=True)
        _atomic_write(folder / DASHBOARD_FILE, content + "\n")
        return True
    except Exception as exc:
        print(f"[ObsidianSync] gagal menulis dashboard: {exc}")
        return False


def sync_pending(sessions: list) -> dict:
    """Menyinkronkan daftar sesi yang tertunda dan mengembalikan ringkasan hasilnya."""
    synced, failed = [], []
    for s in sessions:
        ok = append_session(s)
        (synced if ok else failed).append(s.get("session_id"))
    return {"synced": synced, "failed": failed}
