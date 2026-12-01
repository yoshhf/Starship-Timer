"""Halaman riwayat sesi dan statistik fokus harian."""

from itertools import groupby
import queue
import threading
import tkinter as tk

from config_manager import get_history
from obsidian_sync import append_session
from session_manager import get_pending_sessions, get_today_stats, mark_failed, mark_synced

BG = "#111114"
SURF = "#18181C"
BORDER = "#26262D"
ACC = "#9D7CD8"
TEXT = "#DCDCF0"
DIM = "#5A5A70"
OK = "#4CAF8F"
WARN = "#C8963E"
ERR = "#C74E5B"

STATUS_COLOR = {"synced": OK, "pending": WARN, "failed": ERR}
STATUS_LABEL = {"synced": "synced", "pending": "pending", "failed": "failed"}


class _Separator(tk.Frame):
    def __init__(self, parent, **kw):
        super().__init__(parent, bg=BORDER, height=1, **kw)


class HistoryView(tk.Frame):
    def __init__(self, master, **kw):
        super().__init__(master, bg=BG, **kw)
        self._events: queue.Queue = queue.Queue()
        self._build()
        self._refresh()
        self.after(100, self._drain_events)

    def _drain_events(self):
        try:
            while True:
                self._events.get_nowait()
                self._refresh()
        except queue.Empty:
            pass
        try:
            if self.winfo_exists():
                self.after(100, self._drain_events)
        except tk.TclError:
            pass

    def _build(self):
        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=24, pady=(20, 0))
        tk.Label(top, text="Riwayat", bg=BG, fg=TEXT, font=("Segoe UI", 13, "bold")).pack(side="left")

        self._sync_btn = tk.Label(
            top, text="Sync pending", bg=BG, fg=DIM,
            font=("Segoe UI", 10), cursor="hand2",
        )
        self._sync_btn.bind("<Button-1>", lambda e: self._sync_pending())
        self._sync_btn.bind("<Enter>", lambda e: self._sync_btn.configure(fg=ACC))
        self._sync_btn.bind("<Leave>", lambda e: self._sync_btn.configure(fg=DIM))

        refresh_btn = tk.Label(
            top, text="Refresh", bg=BG, fg=DIM,
            font=("Segoe UI", 10), cursor="hand2", padx=12,
        )
        refresh_btn.pack(side="right")
        refresh_btn.bind("<Button-1>", lambda e: self._refresh())
        refresh_btn.bind("<Enter>", lambda e: refresh_btn.configure(fg=ACC))
        refresh_btn.bind("<Leave>", lambda e: refresh_btn.configure(fg=DIM))

        _Separator(self).pack(fill="x", padx=24, pady=(12, 0))

        stats_row = tk.Frame(self, bg=BG)
        stats_row.pack(fill="x", padx=24, pady=(16, 0))

        self._total_lbl = tk.Label(
            stats_row, text="–", bg=BG, fg=TEXT, font=("Segoe UI", 28, "bold")
        )
        self._total_lbl.pack(side="left")

        tk.Label(
            stats_row, text=" menit fokus hari ini", bg=BG, fg=DIM, font=("Segoe UI", 11)
        ).pack(side="left", pady=(10, 0))

        self._count_lbl = tk.Label(
            stats_row, text="0 sesi", bg=BG, fg=DIM, font=("Segoe UI", 10)
        )
        self._count_lbl.pack(side="right", pady=(10, 0))

        _Separator(self).pack(fill="x", padx=24, pady=(14, 0))

        hdr = tk.Frame(self, bg=BG)
        hdr.pack(fill="x", padx=24, pady=(8, 0))
        for col, w, anchor in [
            ("Waktu", 14, "w"),
            ("Topik", 24, "w"),
            ("Kategori", 12, "w"),
            ("Durasi", 8, "e"),
            ("Status", 10, "e"),
        ]:
            tk.Label(hdr, text=col, bg=BG, fg=DIM, font=("Segoe UI", 9), width=w, anchor=anchor).pack(side="left")

        _Separator(self).pack(fill="x", padx=24, pady=(4, 0))

        wrapper = tk.Frame(self, bg=BG)
        wrapper.pack(fill="both", expand=True, padx=24, pady=(0, 16))

        self._canvas = tk.Canvas(wrapper, bg=BG, highlightthickness=0, bd=0)
        sb = tk.Scrollbar(
            wrapper, orient="vertical", command=self._canvas.yview,
            bg=SURF, troughcolor=BG, activebackground=ACC,
            relief="flat", bd=0, width=6,
        )
        self._canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self._canvas.pack(side="left", fill="both", expand=True)

        self._list_frame = tk.Frame(self._canvas, bg=BG)
        self._canvas_win = self._canvas.create_window((0, 0), window=self._list_frame, anchor="nw")

        self._list_frame.bind("<Configure>", self._on_frame_resize)
        self._canvas.bind("<Configure>", self._on_canvas_resize)

    def on_mousewheel(self, event):
        if self._canvas.winfo_exists():
            if self._list_frame.winfo_reqheight() > self._canvas.winfo_height():
                self._canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _on_frame_resize(self, _=None):
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))

    def _on_canvas_resize(self, e):
        self._canvas.itemconfig(self._canvas_win, width=e.width)

    def _refresh(self):
        stats = get_today_stats()
        total = stats["total_minutes"]
        total_str = str(int(total)) if total == int(total) else f"{total:.1f}"
        self._total_lbl.configure(text=total_str)
        self._count_lbl.configure(text=f"{stats['session_count']} sesi")

        pending = get_pending_sessions()
        if pending:
            self._sync_btn.configure(text=f"Sync ({len(pending)})")
            self._sync_btn.pack(side="right", padx=(0, 8))
        else:
            self._sync_btn.pack_forget()

        for w in self._list_frame.winfo_children():
            w.destroy()

        sessions = list(reversed(get_history()))
        if not sessions:
            tk.Label(self._list_frame, text="Belum ada sesi.", bg=BG, fg=DIM, font=("Segoe UI", 11)).pack(pady=24)
            return

        for date_str, group in groupby(sessions, key=lambda s: s.get("date", "")):
            tk.Label(self._list_frame, text=date_str, bg=BG, fg=DIM, font=("Segoe UI", 9), pady=4).pack(anchor="w")
            for s in group:
                self._render_row(s)
                _Separator(self._list_frame).pack(fill="x")

    def _render_row(self, s: dict):
        status = s.get("sync_status", "pending")
        sc = STATUS_COLOR.get(status, DIM)
        sl = STATUS_LABEL.get(status, status)

        row = tk.Frame(self._list_frame, bg=BG)
        row.pack(fill="x", pady=1)

        time_str = f"{s.get('start_time_display', '?')}–{s.get('end_time_display', '?')}"
        topic = s.get("topic", "Sesi Fokus")
        cat = s.get("category", "")
        dur = f"{s.get('duration_min', 0)} m"

        for txt, w, anchor, color in [
            (time_str, 14, "w", DIM),
            (topic, 24, "w", TEXT),
            (cat, 12, "w", ACC),
            (dur, 8, "e", TEXT),
            (sl, 10, "e", sc),
        ]:
            tk.Label(row, text=txt, bg=BG, fg=color, font=("Segoe UI", 10), width=w, anchor=anchor, pady=6).pack(
                side="left"
            )

    def _sync_pending(self):
        self._sync_btn.configure(text="syncing…", fg=DIM)
        pending = get_pending_sessions()

        def _do():
            for s in pending:
                ok = append_session(s)
                (mark_synced if ok else mark_failed)(s["session_id"])
            self._events.put("refresh")

        threading.Thread(target=_do, daemon=True).start()
