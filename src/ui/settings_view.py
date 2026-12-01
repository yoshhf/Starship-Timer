"""Halaman pengaturan aplikasi (Obsidian, timer custom, kategori, notifikasi)."""

import pathlib
import queue
import threading
import tkinter as tk
from tkinter import filedialog

from config_manager import get_config, set_config
from obsidian_sync import migrate_notes

BG = "#111114"
SURF = "#18181C"
BORDER = "#26262D"
ACC = "#9D7CD8"
TEXT = "#DCDCF0"
DIM = "#5A5A70"
OK = "#4CAF8F"
WARN = "#C8963E"
ERR = "#C74E5B"


class _Separator(tk.Frame):
    def __init__(self, parent, **kw):
        super().__init__(parent, bg=BORDER, height=1, **kw)


class _Toggle(tk.Canvas):
    """Sakelar toggle datar sederhana."""

    W, H = 36, 18

    def __init__(self, parent, variable: tk.BooleanVar, command=None, **kw):
        super().__init__(
            parent, width=self.W, height=self.H,
            bg=BG, highlightthickness=0, bd=0, cursor="hand2", **kw,
        )
        self._var = variable
        self._cmd = command
        self._draw()
        variable.trace_add("write", lambda *_: self._draw())
        self.bind("<Button-1>", self._toggle)

    def _draw(self):
        self.delete("all")
        on = self._var.get()
        fill = ACC if on else SURF
        self.create_rectangle(
            0, 2, self.W, self.H - 2,
            fill=fill, outline=BORDER if not on else fill, width=1,
        )
        x = self.W - 14 if on else 4
        self.create_rectangle(x, 4, x + 10, self.H - 4, fill=TEXT if on else DIM, outline="")

    def _toggle(self, _=None):
        self._var.set(not self._var.get())
        if self._cmd:
            self._cmd()


class SettingsView(tk.Frame):
    def __init__(self, master, on_save=None, **kw):
        super().__init__(master, bg=BG, **kw)
        self._on_save = on_save
        self._cfg = get_config()
        self._canvas: tk.Canvas | None = None
        self._jobs: "queue.Queue[tuple[str, int]]" = queue.Queue()
        self._migrating = False
        self._build()
        self.after(250, self._drain_jobs)

    def _drain_jobs(self):
        try:
            while True:
                kind, count = self._jobs.get_nowait()
                if kind == "migrate":
                    self._migrating = False
                    self._migrate_btn.configure(text="Rapikan catatan", fg=ACC)
                    if count:
                        self._saved_lbl.configure(
                            text=f"✓ {count} catatan dirapikan", fg=OK
                        )
                    else:
                        self._saved_lbl.configure(text="✓ Catatan sudah rapi", fg=OK)
                    self.after(3000, self._clear_saved_label)
        except queue.Empty:
            pass
        except tk.TclError:
            return
        try:
            if self.winfo_exists():
                self.after(250, self._drain_jobs)
        except tk.TclError:
            pass

    def _clear_saved_label(self):
        try:
            if self._saved_lbl.winfo_exists():
                self._saved_lbl.configure(text="")
        except tk.TclError:
            pass

    def _build(self):
        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=24, pady=(20, 0))
        tk.Label(top, text="Pengaturan", bg=BG, fg=TEXT, font=("Segoe UI", 13, "bold")).pack(side="left")

        _Separator(self).pack(fill="x", padx=24, pady=(12, 0))

        canvas = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        self._canvas = canvas
        sb = tk.Scrollbar(
            self, orient="vertical", command=canvas.yview,
            bg=SURF, troughcolor=BG, activebackground=ACC,
            relief="flat", bd=0, width=6,
        )
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        inner = tk.Frame(canvas, bg=BG)
        self._inner = inner
        win_id = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(win_id, width=e.width))

        p = inner

        # Pengaturan Obsidian
        self._section(p, "OBSIDIAN")

        self._path_var = tk.StringVar(value=self._cfg.get("obsidian_daily_notes_path", ""))
        self._row_input(
            p, "Folder vault Obsidian", self._path_var,
            readonly=True, btn_text="Browse", btn_cmd=self._pick_folder,
        )

        self._subfolder_var = tk.StringVar(
            value=self._cfg.get("obsidian_subfolder", "Timer")
        )
        self._row_input(
            p, "Subfolder (dashboard & arsip)", self._subfolder_var
        )

        self._obs_status = tk.Label(p, text="", bg=BG, fg=DIM, font=("Segoe UI", 9))
        self._obs_status.pack(anchor="w", padx=24, pady=(4, 2))
        self._obs_preview = tk.Label(p, text="", bg=BG, fg=DIM, font=("Segoe UI", 9))
        self._obs_preview.pack(anchor="w", padx=24, pady=(0, 4))
        self._update_obs_status()
        self._subfolder_var.trace_add("write", lambda *_: self._update_obs_status())

        self._migrate_btn = tk.Label(
            p, text="Rapikan catatan", bg=SURF, fg=ACC,
            font=("Segoe UI", 9), padx=12, pady=6, cursor="hand2",
            highlightthickness=1, highlightbackground=BORDER,
        )
        self._migrate_btn.pack(anchor="w", padx=24, pady=(2, 8))
        self._migrate_btn.bind("<Button-1>", lambda e: self._start_migrate())
        self._migrate_btn.bind(
            "<Enter>", lambda e: self._migrate_btn.configure(fg=TEXT)
        )
        self._migrate_btn.bind(
            "<Leave>", lambda e: self._migrate_btn.configure(fg=ACC)
        )

        self._heading_var = tk.StringVar(value=self._cfg.get("obsidian_heading", "## ⏱️ Log Belajar"))
        self._row_input(p, "Heading log", self._heading_var)

        tk.Label(p, text="FORMAT LOG", bg=BG, fg=DIM, font=("Segoe UI", 8)).pack(
            anchor="w", padx=24, pady=(16, 4)
        )
        self._fmt_var = tk.StringVar(value=self._cfg.get("log_format", "markdown_table"))
        for val, label in [("markdown_table", "Markdown Table"), ("dataview_inline", "Dataview Inline")]:
            row = tk.Frame(p, bg=BG)
            row.pack(anchor="w", padx=24, pady=2)
            dot = tk.Canvas(row, width=14, height=14, bg=BG, highlightthickness=0, cursor="hand2")
            dot.pack(side="left", padx=(0, 6))
            dot.bind("<Button-1>", lambda e, v=val: self._fmt_var.set(v))
            lbl = tk.Label(row, text=label, bg=BG, fg=TEXT, font=("Segoe UI", 10), cursor="hand2")
            lbl.pack(side="left")
            lbl.bind("<Button-1>", lambda e, v=val: self._fmt_var.set(v))
            self._fmt_var.trace_add("write", lambda *_, d=dot, v=val: self._draw_radio(d, v))
            self._draw_radio(dot, val)

        _Separator(p).pack(fill="x", padx=24, pady=(16, 0))

        # Pengaturan Timer & Durasi Custom
        self._section(p, "TIMER")

        tk.Label(p, text="Preset default", bg=BG, fg=DIM, font=("Segoe UI", 9)).pack(anchor="w", padx=24)
        self._preset_var = tk.StringVar(value=self._cfg.get("default_preset", "Pomodoro"))
        opts = tk.OptionMenu(
            p, self._preset_var, "Pomodoro", "Deep Work", "Long Focus", "Custom", "Flowtime"
        )
        opts.configure(
            bg=SURF, fg=TEXT, activebackground=BORDER, activeforeground=ACC,
            relief="flat", font=("Segoe UI", 10), bd=0,
            highlightthickness=1, highlightbackground=BORDER,
        )
        opts["menu"].configure(
            bg=SURF, fg=TEXT, activebackground=BORDER, activeforeground=ACC, relief="flat"
        )
        opts.pack(anchor="w", padx=24, pady=(4, 12), ipadx=8, ipady=4)

        custom_row = tk.Frame(p, bg=BG)
        custom_row.pack(fill="x", padx=24, pady=(0, 4))

        col_f = tk.Frame(custom_row, bg=BG)
        col_f.pack(side="left", padx=(0, 16))
        tk.Label(col_f, text="Custom Fokus (menit)", bg=BG, fg=DIM, font=("Segoe UI", 9)).pack(anchor="w")
        self._custom_focus_var = tk.StringVar(value=str(self._cfg.get("custom_focus_min", 25)))
        tk.Entry(
            col_f, textvariable=self._custom_focus_var, width=10,
            bg=SURF, fg=TEXT, insertbackground=TEXT, relief="flat",
            font=("Segoe UI", 10),
            highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACC,
        ).pack(anchor="w", pady=(4, 0), ipady=5)

        col_b = tk.Frame(custom_row, bg=BG)
        col_b.pack(side="left")
        tk.Label(col_b, text="Custom Jeda (menit)", bg=BG, fg=DIM, font=("Segoe UI", 9)).pack(anchor="w")
        self._custom_break_var = tk.StringVar(value=str(self._cfg.get("custom_break_min", 5)))
        tk.Entry(
            col_b, textvariable=self._custom_break_var, width=10,
            bg=SURF, fg=TEXT, insertbackground=TEXT, relief="flat",
            font=("Segoe UI", 10),
            highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACC,
        ).pack(anchor="w", pady=(4, 0), ipady=5)

        _Separator(p).pack(fill="x", padx=24, pady=(16, 0))

        # Pengelolaan Kategori
        self._section(p, "KATEGORI")
        self._categories: list[str] = list(
            self._cfg.get("categories", ["#coding", "#kuliah", "#membaca", "#riset", "#menulis"])
        )
        self._cat_list_frame = tk.Frame(p, bg=BG)
        self._cat_list_frame.pack(fill="x", padx=24, pady=(4, 8))
        self._render_categories()

        add_cat_row = tk.Frame(p, bg=BG)
        add_cat_row.pack(fill="x", padx=24, pady=(0, 4))
        self._new_cat_var = tk.StringVar()
        cat_entry = tk.Entry(
            add_cat_row, textvariable=self._new_cat_var,
            bg=SURF, fg=TEXT, insertbackground=TEXT, relief="flat",
            font=("Segoe UI", 10),
            highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACC,
        )
        cat_entry.pack(side="left", fill="x", expand=True, ipady=6)
        cat_entry.bind("<Return>", lambda e: self._add_category())

        add_btn = tk.Label(
            add_cat_row, text="Tambah", bg=SURF, fg=ACC,
            font=("Segoe UI", 9), padx=14, pady=6, cursor="hand2",
            highlightthickness=1, highlightbackground=BORDER,
        )
        add_btn.pack(side="left", padx=(4, 0))
        add_btn.bind("<Button-1>", lambda e: self._add_category())
        add_btn.bind("<Enter>", lambda e: add_btn.configure(fg=TEXT))
        add_btn.bind("<Leave>", lambda e: add_btn.configure(fg=ACC))

        _Separator(p).pack(fill="x", padx=24, pady=(16, 0))

        # Notifikasi & Suara
        self._section(p, "NOTIFIKASI & SUARA")

        self._notif_var = tk.BooleanVar(value=self._cfg.get("notifications_enabled", True))
        self._sound_var = tk.BooleanVar(value=self._cfg.get("sound_enabled", True))
        self._aot_var = tk.BooleanVar(value=self._cfg.get("always_on_top", False))

        for var, label in [
            (self._notif_var, "Notifikasi desktop"),
            (self._sound_var, "Suara chime"),
            (self._aot_var, "Always on Top"),
        ]:
            row = tk.Frame(p, bg=BG)
            row.pack(fill="x", padx=24, pady=5)
            tk.Label(row, text=label, bg=BG, fg=TEXT, font=("Segoe UI", 10)).pack(side="left")
            _Toggle(row, var).pack(side="right")

        _Separator(p).pack(fill="x", padx=24, pady=(16, 0))

        save_row = tk.Frame(p, bg=BG)
        save_row.pack(fill="x", padx=24, pady=(20, 32))

        self._save_btn = tk.Label(
            save_row, text="Simpan", bg=ACC, fg="#FFF",
            font=("Segoe UI", 11, "bold"), padx=24, pady=8, cursor="hand2",
        )
        self._save_btn.pack(side="left")
        self._save_btn.bind("<Button-1>", lambda e: self._save())

        self._saved_lbl = tk.Label(save_row, text="", bg=BG, fg=OK, font=("Segoe UI", 10))
        self._saved_lbl.pack(side="left", padx=12)

    def on_mousewheel(self, event):
        if self._canvas and self._canvas.winfo_exists():
            if self._inner.winfo_reqheight() > self._canvas.winfo_height():
                self._canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _section(self, parent, title: str):
        tk.Label(parent, text=title, bg=BG, fg=DIM, font=("Segoe UI", 8)).pack(
            anchor="w", padx=24, pady=(16, 4)
        )

    def _row_input(
        self, parent, label: str, var: tk.StringVar,
        readonly=False, btn_text=None, btn_cmd=None,
    ):
        tk.Label(parent, text=label, bg=BG, fg=DIM, font=("Segoe UI", 9)).pack(anchor="w", padx=24)
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x", padx=24, pady=(4, 0))
        state = "readonly" if readonly else "normal"
        entry = tk.Entry(
            row, textvariable=var, state=state,
            bg=SURF, fg=TEXT, insertbackground=TEXT, disabledforeground=DIM,
            readonlybackground=SURF, relief="flat", font=("Segoe UI", 10),
            highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACC,
        )
        entry.pack(side="left", fill="x", expand=True, ipady=6)
        if btn_text and btn_cmd:
            btn = tk.Label(
                row, text=btn_text, bg=SURF, fg=DIM,
                font=("Segoe UI", 9), padx=12, pady=6, cursor="hand2",
                highlightthickness=1, highlightbackground=BORDER,
            )
            btn.pack(side="left", padx=(4, 0))
            btn.bind("<Button-1>", lambda e: btn_cmd())
            btn.bind("<Enter>", lambda e: btn.configure(fg=ACC))
            btn.bind("<Leave>", lambda e: btn.configure(fg=DIM))

    def _draw_radio(self, dot: tk.Canvas, val: str):
        dot.delete("all")
        selected = self._fmt_var.get() == val
        dot.create_oval(1, 1, 13, 13, outline=ACC if selected else DIM, width=1)
        if selected:
            dot.create_oval(4, 4, 10, 10, fill=ACC, outline="")

    def _render_categories(self):
        for w in self._cat_list_frame.winfo_children():
            w.destroy()
        for cat in self._categories:
            chip = tk.Frame(
                self._cat_list_frame, bg=SURF,
                highlightthickness=1, highlightbackground=BORDER,
            )
            chip.pack(side="left", padx=(0, 6), pady=2)
            tk.Label(chip, text=cat, bg=SURF, fg=TEXT, font=("Segoe UI", 9), padx=8, pady=3).pack(side="left")
            if len(self._categories) > 1:
                rm = tk.Label(
                    chip, text="×", bg=SURF, fg=DIM,
                    font=("Segoe UI", 9, "bold"), padx=4, pady=3, cursor="hand2",
                )
                rm.pack(side="left")
                rm.bind("<Button-1>", lambda e, c=cat: self._remove_category(c))
                rm.bind("<Enter>", lambda e, w=rm: w.configure(fg=ERR))
                rm.bind("<Leave>", lambda e, w=rm: w.configure(fg=DIM))

    def _add_category(self):
        raw = self._new_cat_var.get().strip()
        if not raw:
            return
        if not raw.startswith("#"):
            raw = "#" + raw
        if raw not in self._categories:
            self._categories.append(raw)
            self._render_categories()
        self._new_cat_var.set("")

    def _remove_category(self, cat: str):
        if cat in self._categories and len(self._categories) > 1:
            self._categories.remove(cat)
            self._render_categories()

    def _pick_folder(self):
        folder = filedialog.askdirectory(title="Pilih folder vault Obsidian")
        if folder:
            self._path_var.set(folder)
            self._update_obs_status()

    def _target_subfolder(self) -> str:
        raw = self._subfolder_var.get().strip().replace("\\", "/")
        parts = [p for p in raw.split("/") if p.strip() and p not in (".", "..")]
        return "/".join(p.strip() for p in parts) or "Timer"

    def _update_obs_status(self):
        path = self._path_var.get()
        sub = self._target_subfolder()
        if not path:
            self._obs_status.configure(
                text="Belum dikonfigurasi — sesi tersimpan sebagai pending sync", fg=WARN
            )
            self._obs_preview.configure(text="")
        elif pathlib.Path(path).is_dir():
            self._obs_status.configure(text=f"✓ {path}", fg=OK)
            self._obs_preview.configure(
                text=f"→ {sub}/Dashboard.md  ·  {sub}/{{tahun}}/{{bulan}}/{{tanggal}}.md"
            )
        else:
            self._obs_status.configure(text="Folder tidak ditemukan", fg=ERR)
            self._obs_preview.configure(text="")

    def _start_migrate(self):
        if self._migrating:
            return
        path = self._path_var.get().strip()
        if not path:
            self._saved_lbl.configure(text="Pilih folder vault dulu", fg=WARN)
            return

        set_config({
            "obsidian_daily_notes_path": path,
            "obsidian_subfolder": self._target_subfolder(),
        })
        self._migrating = True
        self._migrate_btn.configure(text="Merapikan...", fg=DIM)

        def work():
            try:
                count = migrate_notes()
            except Exception as exc:
                print(f"[Settings] migrasi gagal: {exc}")
                count = 0
            self._jobs.put(("migrate", count))

        threading.Thread(target=work, daemon=True).start()

    def _save(self):
        try:
            cf = max(1, min(480, int(self._custom_focus_var.get())))
        except ValueError:
            cf = 25
        try:
            cb = max(0, min(120, int(self._custom_break_var.get())))
        except ValueError:
            cb = 5
        self._custom_focus_var.set(str(cf))
        self._custom_break_var.set(str(cb))

        set_config({
            "obsidian_daily_notes_path": self._path_var.get().strip(),
            "obsidian_subfolder": self._target_subfolder(),
            "obsidian_heading": self._heading_var.get().strip(),
            "log_format": self._fmt_var.get(),
            "default_preset": self._preset_var.get(),
            "custom_focus_min": cf,
            "custom_break_min": cb,
            "categories": list(self._categories),
            "notifications_enabled": self._notif_var.get(),
            "sound_enabled": self._sound_var.get(),
            "always_on_top": self._aot_var.get(),
        })
        self._update_obs_status()
        self._saved_lbl.configure(text="✓ Tersimpan", fg=OK)
        self.after(2000, lambda: self._saved_lbl.configure(text=""))
        if self._on_save:
            self._on_save()
        self._start_migrate()
