"""Jendela utama aplikasi dengan navigasi sidebar dan mini player saat ditutup."""

import tkinter as tk
import customtkinter as ctk

from app_paths import asset_path
from config_manager import get_config, set_config
from sound_manager import ensure_chime_exists
from ui.history_view import HistoryView
from ui.settings_view import SettingsView
from ui.timer_view import FlipClock, TimerView

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

BG = "#111114"
SURF = "#18181C"
BORDER = "#26262D"
ACC = "#9D7CD8"
TEXT = "#DCDCF0"
DIM = "#5A5A70"

NAV_W = 52


class _NavIcon(tk.Canvas):
    """Ikon vektor 24x24 untuk sidebar agar ukuran dan ketebalan garis seragam."""

    def __init__(self, parent, kind: str, color: str = DIM, **kw):
        super().__init__(
            parent, width=24, height=24, bg=SURF,
            highlightthickness=0, bd=0, cursor="hand2", **kw,
        )
        self._kind = kind
        self._color = color
        self.draw(color)

    def draw(self, color: str):
        self._color = color
        self.delete("all")
        c = color
        if self._kind == "brand":
            self.create_polygon(
                12, 3, 14, 10, 21, 12, 14, 14,
                12, 21, 10, 14, 3, 12, 10, 10,
                fill=c, outline="",
            )
        elif self._kind == "timer":
            self.create_oval(4, 4, 20, 20, outline=c, width=1.6)
            self.create_line(12, 12, 12, 7, fill=c, width=1.6)
            self.create_line(12, 12, 16, 14, fill=c, width=1.6)
        elif self._kind == "history":
            self.create_line(4, 7, 20, 7, fill=c, width=1.6)
            self.create_line(4, 12, 20, 12, fill=c, width=1.6)
            self.create_line(4, 17, 15, 17, fill=c, width=1.6)
        elif self._kind == "settings":
            self.create_line(4, 7, 20, 7, fill=c, width=1.5)
            self.create_oval(7, 5, 11, 9, fill=SURF, outline=c, width=1.5)
            self.create_line(4, 12, 20, 12, fill=c, width=1.5)
            self.create_oval(14, 10, 18, 14, fill=SURF, outline=c, width=1.5)
            self.create_line(4, 17, 20, 17, fill=c, width=1.5)
            self.create_oval(9, 15, 13, 19, fill=SURF, outline=c, width=1.5)
        elif self._kind == "pin":
            self.create_line(8, 5, 16, 5, fill=c, width=1.6)
            self.create_line(10, 5, 9, 12, fill=c, width=1.5)
            self.create_line(14, 5, 15, 12, fill=c, width=1.5)
            self.create_line(6, 12, 18, 12, fill=c, width=1.6)
            self.create_line(12, 12, 12, 20, fill=c, width=1.6)


class MainWindow(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Starship - Timer")
        self.geometry("900x640")
        self.minsize(760, 500)
        self.configure(fg_color=BG)

        cfg = get_config()
        self.attributes("-topmost", cfg.get("always_on_top", False))

        self._apply_icon()
        ensure_chime_exists()

        self._timer_view: TimerView | None = None
        self._history_view: HistoryView | None = None
        self._settings_view: SettingsView | None = None
        self._active_view: tk.Widget | None = None
        self._tray: tk.Toplevel | None = None
        self._nav_items: dict[str, tuple[tk.Frame, _NavIcon, tk.Frame]] = {}
        self._current_view = ""

        self._build_layout()
        self._show("timer")

        self.bind_all("<MouseWheel>", self._route_mousewheel)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _apply_icon(self):
        """Memakai ikon dari folder assets untuk judul window dan taskbar."""
        ico = asset_path("icon.ico")
        if not ico.exists():
            return
        try:
            self.iconbitmap(str(ico))
        except Exception:
            pass
        try:
            # Default icon untuk Toplevel tambahan (mini player & tray).
            self.iconbitmap(default=str(ico))
        except Exception:
            pass

    def _build_layout(self):
        nav = tk.Frame(self, bg=SURF, width=NAV_W)
        nav.pack(side="left", fill="y")
        nav.pack_propagate(False)

        tk.Frame(self, bg=BORDER, width=1).pack(side="left", fill="y")

        brand = _NavIcon(nav, "brand", color=ACC)
        brand.configure(cursor="arrow")
        brand.pack(pady=(18, 22))

        for vid in ("timer", "history", "settings"):
            row = tk.Frame(nav, bg=SURF, height=44, cursor="hand2")
            row.pack(fill="x", pady=2)
            row.pack_propagate(False)

            ind = tk.Frame(row, bg=SURF, width=2)
            ind.pack(side="left", fill="y")

            icon = _NavIcon(row, vid, color=DIM)
            icon.place(relx=0.5, rely=0.5, anchor="center")

            for w in (row, icon):
                w.bind("<Button-1>", lambda e, v=vid: self._show(v))
                w.bind("<Enter>", lambda e, ic=icon: ic.draw(TEXT))
                w.bind("<Leave>", lambda e, ic=icon, v=vid: ic.draw(
                    ACC if self._current_view == v else DIM))

            self._nav_items[vid] = (row, icon, ind)

        aot = get_config().get("always_on_top", False)
        self._pin = _NavIcon(nav, "pin", color=ACC if aot else DIM)
        self._pin.pack(side="bottom", pady=16)
        self._pin.bind("<Button-1>", self._toggle_aot)

        self._content = tk.Frame(self, bg=BG)
        self._content.pack(side="right", fill="both", expand=True)

    def _route_mousewheel(self, event):
        if self._active_view and hasattr(self._active_view, "on_mousewheel"):
            self._active_view.on_mousewheel(event)

    def _show(self, view_id: str):
        self._current_view = view_id
        for vid, (row, icon, ind) in self._nav_items.items():
            active = vid == view_id
            icon.draw(ACC if active else DIM)
            ind.configure(bg=ACC if active else SURF)

        # Sembunyikan view aktif tanpa menghancurkan TimerView agar timer tetap berjalan
        if self._active_view:
            self._active_view.pack_forget()

        if view_id == "timer":
            if self._timer_view is None:
                self._timer_view = TimerView(self._content)
            self._active_view = self._timer_view

        elif view_id == "history":
            if self._history_view:
                self._history_view.destroy()
            self._history_view = HistoryView(self._content)
            self._active_view = self._history_view

        elif view_id == "settings":
            if self._settings_view:
                self._settings_view.destroy()
            self._settings_view = SettingsView(self._content, on_save=self._on_settings_saved)
            self._active_view = self._settings_view

        if self._active_view:
            self._active_view.pack(fill="both", expand=True)

    def _on_settings_saved(self):
        cfg = get_config()
        aot = cfg.get("always_on_top", False)
        self.attributes("-topmost", aot)
        self._pin.draw(ACC if aot else DIM)
        if self._timer_view:
            self._timer_view.on_settings_changed()

    def _toggle_aot(self, _=None):
        cfg = get_config()
        val = not cfg.get("always_on_top", False)
        self.attributes("-topmost", val)
        set_config({"always_on_top": val})
        self._pin.draw(ACC if val else DIM)

    def _on_close(self):
        self.withdraw()
        self._show_tray()

    def _show_tray(self):
        """Menampilkan mini countdown player di pojok kanan bawah di atas taskbar."""
        if self._tray and self._tray.winfo_exists():
            self._tray.lift()
            return

        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        pw, ph = 260, 128
        x = sw - pw - 16
        y = sh - ph - 52

        t = tk.Toplevel(self)
        t.geometry(f"{pw}x{ph}+{x}+{y}")
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        t.configure(bg=SURF, highlightthickness=1, highlightbackground=BORDER)
        self._tray = t

        tk.Frame(t, bg=ACC, height=2).pack(fill="x")

        t._dx = t._dy = 0

        def _ds(e):
            t._dx, t._dy = e.x, e.y

        def _dm(e):
            t.geometry(f"+{t.winfo_x() + e.x - t._dx}+{t.winfo_y() + e.y - t._dy}")

        hdr = tk.Frame(t, bg=SURF)
        hdr.pack(fill="x", padx=10, pady=(6, 0))
        hdr.bind("<ButtonPress-1>", _ds)
        hdr.bind("<B1-Motion>", _dm)

        topic_lbl = tk.Label(
            hdr, text="Starship", bg=SURF, fg=DIM,
            font=("Segoe UI", 9), anchor="w",
        )
        topic_lbl.pack(side="left", fill="x", expand=True)
        topic_lbl.bind("<ButtonPress-1>", _ds)
        topic_lbl.bind("<B1-Motion>", _dm)

        quit_lbl = tk.Label(
            hdr, text="✕", bg=SURF, fg=DIM,
            font=("Segoe UI", 9), padx=4, cursor="hand2",
        )
        quit_lbl.pack(side="right")
        quit_lbl.bind("<Button-1>", lambda e: self._quit_app())
        quit_lbl.bind("<Enter>", lambda e: quit_lbl.configure(fg="#C74E5B"))
        quit_lbl.bind("<Leave>", lambda e: quit_lbl.configure(fg=DIM))

        mini_flip = FlipClock(t, font_size=24, fg=TEXT, bg=SURF)
        mini_flip.pack(pady=(2, 2))

        btn_row = tk.Frame(t, bg=SURF)
        btn_row.pack(fill="x", padx=10, pady=(2, 8))

        play_lbl = tk.Label(
            btn_row, text="▶", bg=ACC, fg="#FFF",
            font=("Segoe UI", 9, "bold"), padx=10, pady=3, cursor="hand2",
        )
        play_lbl.pack(side="left", padx=(0, 6))
        play_lbl.bind(
            "<Button-1>",
            lambda e: self._timer_view and self._timer_view._on_start_pause(),
        )

        done_lbl = tk.Label(
            btn_row, text="Selesai", bg=SURF, fg=DIM,
            font=("Segoe UI", 9), padx=6, pady=3, cursor="hand2",
        )
        done_lbl.pack(side="left")
        done_lbl.bind(
            "<Button-1>",
            lambda e: self._timer_view and self._timer_view._on_finish(),
        )
        done_lbl.bind("<Enter>", lambda e: done_lbl.configure(fg=TEXT))
        done_lbl.bind("<Leave>", lambda e: done_lbl.configure(fg=DIM))

        full_lbl = tk.Label(
            btn_row, text="⛶ Buka", bg=SURF, fg=ACC,
            font=("Segoe UI", 9, "bold"), padx=8, pady=3, cursor="hand2",
        )
        full_lbl.pack(side="right")
        full_lbl.bind("<Button-1>", lambda e: self._restore())
        full_lbl.bind("<Enter>", lambda e: full_lbl.configure(fg=TEXT))
        full_lbl.bind("<Leave>", lambda e: full_lbl.configure(fg=ACC))

        def _refresh_tray():
            if not t.winfo_exists():
                return
            if self._timer_view:
                t_str, color, topic, state = self._timer_view.get_mini_state()
                topic_lbl.configure(text=f"{topic[:20]} · {state}")
                mini_flip.set_time(t_str, color=color)
                if state in ("breaking", "pre_break"):
                    play_lbl.configure(text="⏭")
                else:
                    play_lbl.configure(text="⏸" if state == "running" else "▶")
            t.after(250, _refresh_tray)

        _refresh_tray()

    def _restore(self):
        if self._tray and self._tray.winfo_exists():
            self._tray.destroy()
        self.deiconify()
        self.lift()
        self.focus_force()

    def _quit_app(self):
        if self._tray and self._tray.winfo_exists():
            self._tray.destroy()
        self.destroy()
