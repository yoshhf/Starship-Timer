"""Halaman utama timer dengan FlipClock, pilihan kategori, Focus Mode, dan Mini Mode."""

import queue
import threading
import tkinter as tk
import tkinter.font as tkfont
from math import ceil
from tkinter import messagebox

from config_manager import get_config
from obsidian_sync import append_session
from session_manager import create_session, finish_session, mark_failed, mark_synced
from sound_manager import play_chime
from timer_engine import PRESETS, TimerEngine

try:
    from plyer import notification as _plyer
    _HAS_PLYER = True
except Exception:
    _HAS_PLYER = False

BG = "#111114"
SURF = "#18181C"
BORDER = "#26262D"
ACC = "#9D7CD8"
ACC2 = "#7AA2F7"
TEXT = "#DCDCF0"
DIM = "#5A5A70"
OK = "#4CAF8F"
WARN = "#C8963E"
ERR = "#C74E5B"

STRIP_PRESETS = ["Pomodoro", "Deep Work", "Long Focus", "Custom", "Flowtime"]
DEFAULT_TAGS = ["#coding", "#kuliah", "#membaca", "#riset", "#menulis"]


def _fmt(seconds: float) -> str:
    s = max(0, int(seconds))
    h, r = divmod(s, 3600)
    m, s = divmod(r, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def _notify(title: str, msg: str) -> None:
    if not _HAS_PLYER:
        return
    try:
        _plyer.notify(title=title, message=msg, app_name="Starship", timeout=5)
    except Exception:
        pass


class FlipDigit(tk.Canvas):
    """Kanvas satu karakter dengan animasi geser ke bawah saat angka berubah."""

    STEPS = 10
    MS = 18

    def __init__(self, parent, font_size: int, fg: str, bg: str, **kw):
        self._fs = font_size
        self._fg = fg
        self._bg_col = bg
        # Ukur dimensi font aktual agar tidak terpotong pada skala DPI Windows
        self._font_obj = tkfont.Font(family="Segoe UI", size=font_size, weight="bold")
        cw = max(self._font_obj.measure("0") + 8, 1)
        ch = max(self._font_obj.metrics("linespace") + 4, 1)
        self._cw, self._ch = cw, ch
        super().__init__(parent, width=cw, height=ch, bg=bg, highlightthickness=0, bd=0, **kw)
        self._ch_val = ""
        self._animating = False

    def set_fg(self, fg: str):
        if fg != self._fg:
            self._fg = fg
            if self._ch_val and not self._animating:
                self._draw(self._ch_val)

    def set_char(self, ch: str, animate: bool = True):
        if ch == self._ch_val:
            return
        old, self._ch_val = self._ch_val, ch
        if animate and old:
            self._run_anim(old, ch)
        else:
            self._draw(ch)

    def _draw(self, ch: str):
        self.delete("all")
        self.create_text(
            self._cw // 2, self._ch // 2, text=ch,
            font=self._font_obj, fill=self._fg, anchor="center",
        )

    def _run_anim(self, old: str, new: str):
        if self._animating:
            self._draw(new)
            return
        self._animating = True
        self._step = 0
        self._anim_old, self._anim_new = old, new
        self._tick()

    def _tick(self):
        t = self._step / self.STEPS
        ease = t * (2 - t)

        cx, cy = self._cw // 2, self._ch // 2
        offset = int(ease * self._ch)

        self.delete("all")
        if self._anim_old:
            self.create_text(
                cx, cy + offset, text=self._anim_old,
                font=self._font_obj, fill=self._fg, anchor="center",
            )
        new_y = cy - self._ch + offset
        self.create_text(
            cx, new_y, text=self._anim_new,
            font=self._font_obj, fill=self._fg, anchor="center",
        )

        self._step += 1
        if self._step <= self.STEPS:
            self.after(self.MS, self._tick)
        else:
            self._animating = False
            self._draw(self._anim_new)


class FlipClock(tk.Frame):
    """Susunan digit FlipDigit dan pemisah titik dua."""

    def __init__(self, parent, font_size: int = 72, fg: str = TEXT, bg: str = BG, **kw):
        super().__init__(parent, bg=bg, **kw)
        self._fs, self._fg, self._bg = font_size, fg, bg
        self._widgets: list = []
        self._current = ""

    def set_time(self, time_str: str, color: str | None = None):
        if color and color != self._fg:
            self._fg = color
            self._current = ""

        if len(time_str) != len(self._current):
            self._rebuild(time_str)

        for i, ch in enumerate(time_str):
            typ, w = self._widgets[i]
            if typ == "digit":
                w.set_fg(self._fg)
                w.set_char(ch)
            else:
                w.configure(fg=self._fg)

        self._current = time_str

    def _rebuild(self, time_str: str):
        for w in self.winfo_children():
            w.destroy()
        self._widgets = []
        for ch in time_str:
            if ch == ":":
                lbl = tk.Label(
                    self, text=":", bg=self._bg, fg=self._fg,
                    font=("Segoe UI", self._fs, "bold"), pady=0,
                )
                lbl.pack(side="left", padx=1)
                self._widgets.append(("colon", lbl))
            else:
                d = FlipDigit(self, self._fs, self._fg, self._bg)
                d.pack(side="left")
                self._widgets.append(("digit", d))


class ChipSelector(tk.Frame):
    """Pemilih kategori berbentuk chip dengan input tag manual."""

    def __init__(self, parent, tags: list, bg: str = BG, **kw):
        super().__init__(parent, bg=bg, **kw)
        self._bg = bg
        self._tags = tags
        self._selected = tags[0] if tags else ""
        self._btns: dict[str, tk.Label] = {}
        self._custom_var = tk.StringVar()
        self._build(tags)

    def _build(self, tags: list):
        for w in self.winfo_children():
            w.destroy()
        self._btns = {}

        wrap = tk.Frame(self, bg=self._bg)
        wrap.pack(anchor="w")

        for tag in tags:
            lbl = tk.Label(
                wrap, text=tag, bg=self._bg,
                fg=TEXT if tag == self._selected else DIM,
                font=("Segoe UI", 9),
                padx=10, pady=3, cursor="hand2", relief="flat",
                highlightthickness=1,
                highlightbackground=ACC if tag == self._selected else BORDER,
            )
            lbl.pack(side="left", padx=(0, 4))
            lbl.bind("<Button-1>", lambda e, t=tag: self._pick(t))
            self._btns[tag] = lbl

        custom_row = tk.Frame(self, bg=self._bg)
        custom_row.pack(anchor="w", pady=(6, 0))
        tk.Label(custom_row, text="atau ketik:", bg=self._bg, fg=DIM, font=("Segoe UI", 9)).pack(
            side="left", padx=(0, 6)
        )
        self._custom_entry = tk.Entry(
            custom_row, textvariable=self._custom_var, width=14,
            bg=SURF, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", 9),
            highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACC,
        )
        self._custom_entry.pack(side="left", ipady=3)
        self._custom_var.trace_add("write", self._on_custom_type)

    def _pick(self, tag: str):
        self._selected = tag
        self._custom_var.set("")
        for t, lbl in self._btns.items():
            active = t == tag
            lbl.configure(
                fg=TEXT if active else DIM,
                highlightbackground=ACC if active else BORDER,
            )

    def _on_custom_type(self, *_):
        v = self._custom_var.get().strip()
        if v:
            self._selected = v
            for lbl in self._btns.values():
                lbl.configure(fg=DIM, highlightbackground=BORDER)

    def get(self) -> str:
        return self._custom_var.get().strip() or self._selected

    def set_tags(self, tags: list):
        prev = self._selected
        self._tags = tags
        self._selected = prev if prev in tags else (tags[0] if tags else "")
        self._build(tags)
        if self._selected in tags:
            self._pick(self._selected)


class TimerView(tk.Frame):
    def __init__(self, master, **kw):
        super().__init__(master, bg=BG, **kw)
        self._engine: TimerEngine | None = None
        self._session: dict | None = None
        self._mini_win: tk.Toplevel | None = None
        self._active_preset: str = "Pomodoro"
        self._focus_mode = False
        # Semua callback dari thread timer dikirim lewat queue lalu diproses di main thread.
        self._events: queue.Queue = queue.Queue()
        self._build()

    def _build(self):
        cfg = get_config()

        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=24, pady=(20, 0))
        tk.Label(top, text="Timer", bg=BG, fg=TEXT, font=("Segoe UI", 13, "bold")).pack(side="left")
        self._focus_btn = tk.Label(top, text="Focus Mode", bg=BG, fg=DIM, font=("Segoe UI", 10), cursor="hand2")
        self._focus_btn.pack(side="right")
        self._focus_btn.bind("<Button-1>", self._toggle_focus)

        tk.Frame(self, bg=BORDER, height=1).pack(fill="x", padx=24, pady=(12, 0))

        self._canvas = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        sb = tk.Scrollbar(
            self, orient="vertical", command=self._canvas.yview,
            bg=SURF, troughcolor=BG, activebackground=ACC,
            relief="flat", bd=0, width=6,
        )
        self._canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self._canvas.pack(side="left", fill="both", expand=True)

        body = tk.Frame(self._canvas, bg=BG)
        self._body = body
        win_id = self._canvas.create_window((0, 0), window=body, anchor="nw")
        body.bind("<Configure>", lambda e: self._canvas.configure(scrollregion=self._canvas.bbox("all")))
        self._canvas.bind("<Configure>", lambda e: self._canvas.itemconfig(win_id, width=e.width))

        self._strip = tk.Frame(body, bg=BG)
        self._strip.pack(fill="x", padx=24, pady=(14, 0))

        self._preset_var = tk.StringVar(value=cfg.get("default_preset", "Pomodoro"))
        self._preset_btns: dict[str, tuple[tk.Label, tk.Frame]] = {}

        for name in STRIP_PRESETS:
            cell = tk.Frame(self._strip, bg=BG, cursor="hand2")
            cell.pack(side="left", padx=(0, 16))
            lbl = tk.Label(cell, text=name, bg=BG, font=("Segoe UI", 10), cursor="hand2")
            lbl.pack()
            bar = tk.Frame(cell, height=2, bg=BG)
            bar.pack(fill="x", pady=(3, 0))
            cell.bind("<Button-1>", lambda e, n=name: self._pick_preset(n))
            lbl.bind("<Button-1>", lambda e, n=name: self._pick_preset(n))
            self._preset_btns[name] = (lbl, bar)

        self._update_preset_strip()

        self._clock_wrap = tk.Frame(body, bg=BG)
        self._clock_wrap.pack(pady=(24, 0))

        self._flip = FlipClock(self._clock_wrap, font_size=64, fg=TEXT, bg=BG)
        self._flip.pack()

        self._state_lbl = tk.Label(self._clock_wrap, text="ready", bg=BG, fg=DIM, font=("Segoe UI", 10))
        self._state_lbl.pack(pady=(4, 0))

        self._prog_bg = tk.Frame(body, bg=BORDER, height=2)
        self._prog_bg.pack(fill="x", padx=24, pady=(12, 0))
        self._prog_bar = tk.Frame(self._prog_bg, bg=ACC, height=2)
        self._prog_bar.place(x=0, y=0, relwidth=0.0, relheight=1.0)

        # Banner mode istirahat (disembunyikan sampai timer fokus selesai).
        self._break_banner = tk.Frame(
            body, bg=SURF, highlightthickness=1, highlightbackground=BORDER,
        )
        self._break_lbl = tk.Label(
            self._break_banner, text="", bg=SURF, fg=OK,
            font=("Segoe UI", 10), anchor="w",
        )
        self._break_lbl.pack(side="left", padx=12, pady=8, fill="x", expand=True)
        self._break_skip = tk.Label(
            self._break_banner, text="Lewati", bg=SURF, fg=DIM,
            font=("Segoe UI", 9), padx=10, cursor="hand2",
        )
        self._break_skip.pack(side="right", padx=10)
        self._break_skip.bind("<Button-1>", lambda e: self._skip_break())
        self._break_skip.bind("<Enter>", lambda e: self._break_skip.configure(fg=TEXT))
        self._break_skip.bind("<Leave>", lambda e: self._break_skip.configure(fg=DIM))

        self._inputs = tk.Frame(body, bg=BG)
        self._inputs.pack(fill="x", padx=24, pady=(20, 0))

        tk.Label(self._inputs, text="Topik", bg=BG, fg=DIM, font=("Segoe UI", 9)).pack(anchor="w")
        self._topic_var = tk.StringVar()
        tk.Entry(
            self._inputs, textvariable=self._topic_var,
            bg=SURF, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", 12),
            highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACC,
        ).pack(fill="x", pady=(4, 14), ipady=7)

        tk.Label(self._inputs, text="Kategori", bg=BG, fg=DIM, font=("Segoe UI", 9)).pack(anchor="w")
        self._chips = ChipSelector(self._inputs, cfg.get("categories", DEFAULT_TAGS), bg=BG)
        self._chips.pack(anchor="w", pady=(4, 14))

        tk.Label(self._inputs, text="Catatan", bg=BG, fg=DIM, font=("Segoe UI", 9)).pack(anchor="w")
        self._note_text = tk.Text(
            self._inputs, height=3, wrap="word",
            bg=SURF, fg=TEXT, insertbackground=TEXT, relief="flat", font=("Segoe UI", 10),
            highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACC,
            padx=8, pady=6,
        )
        self._note_text.pack(fill="x", pady=(4, 0))

        self._ctrl_sep = tk.Frame(body, bg=BORDER, height=1)
        self._ctrl_sep.pack(fill="x", padx=24, pady=(18, 0))
        self._ctrl = tk.Frame(body, bg=BG)
        self._ctrl.pack(fill="x", padx=24, pady=(12, 0))

        self._btn_start = tk.Label(
            self._ctrl, text="Start", bg=ACC, fg="#FFF",
            font=("Segoe UI", 11, "bold"), padx=28, pady=8, cursor="hand2",
        )
        self._btn_start.pack(side="left", padx=(0, 10))
        self._btn_start.bind("<Button-1>", lambda e: self._on_start_pause())

        for txt, cmd, side in [
            ("Reset", self._on_reset, "left"),
            ("Selesai & Catat", self._on_finish, "left"),
            ("Mini", self._open_mini, "right"),
        ]:
            lbl = tk.Label(self._ctrl, text=txt, bg=BG, fg=DIM, font=("Segoe UI", 10), padx=8, cursor="hand2")
            lbl.pack(side=side)
            lbl.bind("<Button-1>", lambda e, c=cmd: c())
            lbl.bind("<Enter>", lambda e, b=lbl: b.configure(fg=TEXT))
            lbl.bind("<Leave>", lambda e, b=lbl: b.configure(fg=DIM))

        self._sync_lbl = tk.Label(body, text="", bg=BG, fg=DIM, font=("Segoe UI", 9))
        self._sync_lbl.pack(anchor="w", padx=24, pady=(8, 24))

        self.after(200, self._bind_space)
        self.after(60, self._drain_events)
        self._reset_clock_display()

    # ------------------------------------------------------------------ events

    def _drain_events(self):
        try:
            while True:
                self._handle_event(self._events.get_nowait())
        except queue.Empty:
            pass
        except tk.TclError:
            return
        try:
            if self.winfo_exists():
                self.after(60, self._drain_events)
        except tk.TclError:
            pass

    def _handle_event(self, event):
        kind = event[0]
        if kind == "tick":
            self._tick_ui(event[1], event[2], event[3])
        elif kind == "finish":
            self._handle_finish()
        elif kind == "pre_break":
            self._handle_pre_break(event[1])
        elif kind == "break_start":
            self._handle_break_start()
        elif kind == "break_tick":
            self._handle_break_tick(event[1])
        elif kind == "break_done":
            self._handle_break_done()
        elif kind == "sync":
            self._handle_sync(event[1])

    def on_mousewheel(self, event):
        if hasattr(self, "_canvas") and self._canvas.winfo_exists():
            if self._body.winfo_reqheight() > self._canvas.winfo_height():
                self._canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    # ------------------------------------------------------------------ preset

    def _update_preset_strip(self):
        sel = self._preset_var.get()
        for name, (lbl, bar) in self._preset_btns.items():
            active = name == sel
            lbl.configure(fg=TEXT if active else DIM)
            bar.configure(bg=ACC if active else BG)

    def _pick_preset(self, name: str):
        self._preset_var.set(name)
        self._update_preset_strip()
        if not self._engine or self._engine.state == "idle":
            self._reset_clock_display()

    def _reset_clock_display(self):
        p = self._preset_var.get()
        cfg = get_config()
        self._hide_break_banner()
        if p == "Flowtime":
            self._flip.set_time("00:00", color=ACC2)
        elif p == "Custom":
            secs = int(cfg.get("custom_focus_min", 25) * 60)
            self._flip.set_time(_fmt(secs), color=TEXT)
        else:
            pr = PRESETS.get(p, PRESETS["Pomodoro"])
            self._flip.set_time(_fmt(pr["focus"]), color=TEXT)
        self._state_lbl.configure(text="ready")
        self._prog_bar.place(relwidth=0.0)

    def on_settings_changed(self):
        """Memperbarui kategori dan preset bawaan setelah pengaturan disimpan."""
        cfg = get_config()
        self._chips.set_tags(cfg.get("categories", DEFAULT_TAGS))
        default = cfg.get("default_preset", "Pomodoro")
        if default not in STRIP_PRESETS:
            default = "Pomodoro"
        if not self._engine or self._engine.state == "idle":
            self._preset_var.set(default)
            self._update_preset_strip()
            self._reset_clock_display()

    def get_mini_state(self) -> tuple[str, str, str, str]:
        """Mengembalikan ringkasan status timer untuk mini player dan tray."""
        cfg = get_config()
        engine = self._engine
        state = engine.state if engine else "idle"
        p = self._active_preset if state != "idle" else self._preset_var.get()
        flowtime = p == "Flowtime"

        if engine and state == "breaking":
            t_str, color, label = _fmt(engine.break_remaining), OK, "istirahat"
        elif engine and state == "pre_break":
            t_str, color, label = _fmt(engine.pre_break_remaining), WARN, "siap istirahat"
        elif engine and state != "idle":
            t_str = _fmt(engine.elapsed if flowtime else engine.remaining)
            color = ACC2 if flowtime else TEXT
            label = state
        else:
            if flowtime:
                t_str = "00:00"
            elif p == "Custom":
                t_str = _fmt(int(cfg.get("custom_focus_min", 25) * 60))
            else:
                t_str = _fmt(PRESETS.get(p, PRESETS["Pomodoro"])["focus"])
            color, label = TEXT, "ready"

        topic = (self._session["topic"] if self._session else self._topic_var.get().strip()) or "Starship"
        return t_str, color, topic, label

    # ------------------------------------------------------------------ engine

    def _make_engine(self) -> TimerEngine:
        cfg = get_config()
        p = self._preset_var.get()
        flowtime = p == "Flowtime"
        pr = PRESETS.get(p, PRESETS["Pomodoro"])
        if p == "Custom":
            focus = max(1, int(cfg.get("custom_focus_min", 25) * 60))
            brk = max(0, int(cfg.get("custom_break_min", 5) * 60))
        else:
            focus = pr["focus"] if not flowtime else 0
            brk = pr["break"] if not flowtime else 0
        return TimerEngine(
            preset=p, focus_seconds=focus, break_seconds=brk, flowtime=flowtime,
            on_tick=self._on_tick, on_finish=self._on_focus_done,
            on_pre_break_tick=self._on_pre_break_tick,
            on_break_start=self._on_break_start,
            on_break_tick=self._on_break_tick,
            on_break_finish=self._on_break_done,
        )

    def _set_start_btn(self, text: str, bg: str, fg: str):
        self._btn_start.configure(text=text, bg=bg, fg=fg)
        if getattr(self, "_fc_start", None) is not None and self._fc_start.winfo_exists():
            self._fc_start.configure(text=text, bg=bg, fg=fg)

    def _on_start_pause(self):
        state = self._engine.state if self._engine else "idle"
        if state in ("pre_break", "breaking"):
            self._skip_break()
            return
        if state == "idle":
            self._start_session()
        elif state == "running":
            self._engine.pause()
            self._set_start_btn("Resume", SURF, ACC)
            self._state_lbl.configure(text="paused")
        elif state == "paused":
            self._engine.resume()
            self._set_start_btn("Pause", ACC, "#FFF")
            self._state_lbl.configure(text="focusing")

    def _get_note(self) -> str:
        return self._note_text.get("1.0", "end").strip()

    def _start_session(self):
        cfg = get_config()
        p = self._preset_var.get()
        self._active_preset = p
        flowtime = p == "Flowtime"
        pr = PRESETS.get(p, PRESETS["Pomodoro"])
        if p == "Custom":
            focus_s = max(1, int(cfg.get("custom_focus_min", 25) * 60))
        else:
            focus_s = pr["focus"] if not flowtime else 0

        self._session = create_session(
            preset=p,
            topic=self._topic_var.get(),
            category=self._chips.get(),
            note=self._get_note(),
            flowtime=flowtime,
            focus_seconds=focus_s,
        )
        self._engine = self._make_engine()
        self._hide_break_banner()
        self._set_start_btn("Pause", ACC, "#FFF")
        self._state_lbl.configure(text="focusing")
        self._sync_lbl.configure(text="")
        self._engine.start()

    def _on_reset(self):
        if self._engine and self._engine.state in ("running", "paused", "pre_break", "breaking"):
            if not messagebox.askyesno("Reset", "Batalkan sesi ini?", icon="warning"):
                return
        if self._engine:
            self._engine.reset()
            self._engine = None
        self._session = None
        self._hide_break_banner()
        self._set_start_btn("Start", ACC, "#FFF")
        self._sync_lbl.configure(text="")
        self._reset_clock_display()

    def _on_finish(self):
        if not self._engine or not self._session:
            return
        actual = self._engine.finish_early()
        self._engine = None
        self._hide_break_banner()
        self._commit_session(actual)
        self._state_lbl.configure(text="done ✓")
        self._prog_bar.place(relwidth=1.0)

    def _skip_break(self):
        if self._engine:
            self._engine.skip_break()
        self._engine = None
        self._hide_break_banner()
        self._set_start_btn("Start", ACC, "#FFF")
        self._reset_clock_display()

    def _on_space(self, event: tk.Event):
        if isinstance(self.focus_get(), (tk.Entry, tk.Text)):
            return
        self._on_start_pause()

    def _bind_space(self):
        try:
            self.winfo_toplevel().bind("<space>", self._on_space)
        except Exception:
            pass

    # ------------------------------------------------------- timer callbacks

    def _on_tick(self, elapsed: float, remaining: float):
        p = self._active_preset
        flowtime = p == "Flowtime"
        display = _fmt(elapsed) if flowtime else _fmt(remaining)
        color = ACC2 if flowtime else TEXT
        ratio = 0.0
        engine = self._engine
        if not flowtime and engine and engine.focus_seconds > 0:
            ratio = min(elapsed / engine.focus_seconds, 1.0)
        self._events.put(("tick", display, color, ratio))

    def _tick_ui(self, display: str, color: str, ratio: float):
        self._flip.set_time(display, color=color)
        self._prog_bar.place(relwidth=ratio)

    def _on_focus_done(self):
        self._events.put(("finish",))

    def _on_pre_break_tick(self, remaining: float):
        self._events.put(("pre_break", remaining))

    def _on_break_start(self):
        self._events.put(("break_start",))

    def _on_break_tick(self, remaining: float):
        self._events.put(("break_tick", remaining))

    def _on_break_done(self):
        self._events.put(("break_done",))

    # ---------------------------------------------------------- event handler

    def _handle_finish(self):
        engine = self._engine
        if not engine or not self._session:
            return
        will_break = engine.break_seconds > 0 and not engine.flowtime
        self._commit_session(engine.elapsed)
        if not will_break:
            self._engine = None
            self._state_lbl.configure(text="done ✓")
            self._prog_bar.place(relwidth=1.0)

    def _handle_pre_break(self, remaining: float):
        if not self._engine:
            return
        self._show_break_banner("Sesi selesai — istirahat segera dimulai")
        self._state_lbl.configure(text=f"istirahat dalam {max(0, ceil(remaining))} detik")
        self._flip.set_time(_fmt(remaining), color=WARN)
        engine = self._engine
        if engine and engine.pre_break_seconds > 0:
            self._prog_bar.place(relwidth=max(0.0, min(remaining / engine.pre_break_seconds, 1.0)))

    def _handle_break_start(self):
        if not self._engine:
            return
        self._show_break_banner("☕ Mode Istirahat — rehat sejenak")
        self._state_lbl.configure(text="istirahat")
        self._set_start_btn("Lewati", SURF, OK)
        self._chime()
        self._notify_cfg("Starship", "Waktunya istirahat sejenak ☕")

    def _handle_break_tick(self, remaining: float):
        if not self._engine:
            return
        self._flip.set_time(_fmt(remaining), color=OK)
        engine = self._engine
        if engine and engine.break_seconds > 0:
            self._prog_bar.place(
                relwidth=max(0.0, min(1.0 - remaining / engine.break_seconds, 1.0))
            )

    def _handle_break_done(self):
        if self._engine is None:
            return
        self._engine = None
        self._hide_break_banner()
        self._set_start_btn("Start", ACC, "#FFF")
        self._reset_clock_display()
        self._chime()
        self._notify_cfg("Starship", "Istirahat selesai — siap fokus lagi?")

    def _handle_sync(self, ok: bool):
        if ok:
            self._sync_lbl.configure(text="synced to obsidian", fg=OK)
        else:
            self._sync_lbl.configure(text="pending sync", fg=WARN)

    def _commit_session(self, actual: float):
        session = self._session
        if not session:
            return
        self._session = None
        session = finish_session(session, actual)
        self._set_start_btn("Start", ACC, "#FFF")
        self._sync_lbl.configure(text="")
        if self._engine is None:
            self._state_lbl.configure(text="done ✓")
            self._prog_bar.place(relwidth=1.0)
        self._chime()
        self._notify_cfg("Starship", "Sesi selesai — log tersimpan.")

        cfg = get_config()

        def _sync():
            ok = False
            if cfg.get("obsidian_daily_notes_path"):
                ok = append_session(session)
            (mark_synced if ok else mark_failed)(session["session_id"])
            self._events.put(("sync", ok))

        threading.Thread(target=_sync, daemon=True).start()

    # ------------------------------------------------------------------ extras

    def _chime(self):
        if get_config().get("sound_enabled", True):
            play_chime()

    def _notify_cfg(self, title: str, msg: str):
        if get_config().get("notifications_enabled", True):
            _notify(title, msg)

    def _show_break_banner(self, text: str):
        if not hasattr(self, "_break_banner"):
            return
        self._break_lbl.configure(text=text)
        if not self._break_banner.winfo_manager():
            self._break_banner.pack(
                fill="x", padx=24, pady=(12, 0), before=self._clock_wrap
            )

    def _hide_break_banner(self):
        if hasattr(self, "_break_banner") and self._break_banner.winfo_manager():
            self._break_banner.pack_forget()

    def _toggle_focus(self, _=None):
        self._focus_mode = not self._focus_mode
        if self._focus_mode:
            self._strip.pack_forget()
            self._inputs.pack_forget()
            self._ctrl_sep.pack_forget()
            self._ctrl.pack_forget()
            self._sync_lbl.pack_forget()

            self._fc = tk.Frame(self._body, bg=BG)
            self._fc.pack(pady=(16, 0))
            start_lbl = tk.Label(
                self._fc,
                text=self._btn_start.cget("text"),
                bg=self._btn_start.cget("bg"),
                fg=self._btn_start.cget("fg"),
                font=("Segoe UI", 11, "bold"),
                padx=24, pady=7, cursor="hand2",
            )
            start_lbl.pack(side="left", padx=(0, 12))
            start_lbl.bind("<Button-1>", lambda e: self._on_start_pause())
            self._fc_start = start_lbl

            done_lbl = tk.Label(self._fc, text="Selesai", bg=BG, fg=DIM, font=("Segoe UI", 10), padx=8, cursor="hand2")
            done_lbl.pack(side="left")
            done_lbl.bind("<Button-1>", lambda e: self._on_finish())
            self._focus_btn.configure(text="Exit Focus", fg=ACC)
        else:
            if hasattr(self, "_fc"):
                self._fc.destroy()
            self._strip.pack(fill="x", padx=24, pady=(14, 0), before=self._clock_wrap)
            self._inputs.pack(fill="x", padx=24, pady=(20, 0))
            self._ctrl_sep.pack(fill="x", padx=24, pady=(18, 0))
            self._ctrl.pack(fill="x", padx=24, pady=(12, 0))
            self._sync_lbl.pack(anchor="w", padx=24, pady=(8, 24))
            self._focus_btn.configure(text="Focus Mode", fg=DIM)

    def _open_mini(self):
        if self._mini_win and self._mini_win.winfo_exists():
            self._mini_win.lift()
            return
        win = tk.Toplevel(self)
        win.title("")
        win.geometry("240x96+100+100")
        win.configure(bg=SURF)
        win.attributes("-topmost", True)
        win.overrideredirect(True)
        self._mini_win = win

        tk.Frame(win, bg=ACC, height=2).pack(fill="x")

        win._dx = win._dy = 0

        def _ds(e):
            win._dx, win._dy = e.x, e.y

        def _dm(e):
            win.geometry(f"+{win.winfo_x() + e.x - win._dx}+{win.winfo_y() + e.y - win._dy}")

        topic = self._session["topic"] if self._session else "Starship"
        tl = tk.Label(win, text=topic[:30], bg=SURF, fg=DIM, font=("Segoe UI", 9))
        tl.pack(pady=(6, 0))
        tl.bind("<ButtonPress-1>", _ds)
        tl.bind("<B1-Motion>", _dm)

        mc = tk.Label(win, text="00:00", bg=SURF, fg=TEXT, font=("Segoe UI", 26, "bold"))
        mc.pack()
        mc.bind("<ButtonPress-1>", _ds)
        mc.bind("<B1-Motion>", _dm)

        def _refresh():
            if not win.winfo_exists():
                return
            t_str, color, _, _ = self.get_mini_state()
            mc.configure(text=t_str, fg=color)
            win.after(300, _refresh)

        _refresh()

        btn_row = tk.Frame(win, bg=SURF)
        btn_row.pack(pady=4)
        for txt, cmd in [("⏸/▶", self._on_start_pause), ("Selesai", self._on_finish)]:
            b = tk.Label(btn_row, text=txt, bg=SURF, fg=DIM, font=("Segoe UI", 9), padx=8, cursor="hand2")
            b.pack(side="left")
            b.bind("<Button-1>", lambda e, c=cmd: c())
            b.bind("<Enter>", lambda e, w=b: w.configure(fg=ACC))
            b.bind("<Leave>", lambda e, w=b: w.configure(fg=DIM))

        close_btn = tk.Label(win, text="✕", bg=SURF, fg=DIM, font=("Segoe UI", 9), cursor="hand2")
        close_btn.place(relx=1.0, rely=0.0, anchor="ne", x=-4, y=4)
        close_btn.bind("<Button-1>", lambda e: win.destroy())
        close_btn.bind("<Enter>", lambda e: close_btn.configure(fg=ERR))
        close_btn.bind("<Leave>", lambda e: close_btn.configure(fg=DIM))
