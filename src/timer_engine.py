"""Mesin timer berbasis time.monotonic() agar akurat terhadap perubahan jam sistem."""

import threading
import time
from typing import Callable, Optional

PRESETS = {
    "Pomodoro": {"focus": 25 * 60, "break": 5 * 60},
    "Deep Work": {"focus": 50 * 60, "break": 10 * 60},
    "Long Focus": {"focus": 90 * 60, "break": 15 * 60},
    "Custom": {"focus": 25 * 60, "break": 5 * 60},
    "Flowtime": {"focus": 0, "break": 0},
}

MAX_DURATION_SECONDS = 8 * 60 * 60


class TimerEngine:
    """Pengatur siklus timer (idle -> running -> paused -> finished/breaking)."""

    def __init__(
        self,
        preset: str = "Pomodoro",
        focus_seconds: int = 0,
        break_seconds: int = 0,
        flowtime: bool = False,
        on_tick: Optional[Callable[[float, float], None]] = None,
        on_finish: Optional[Callable[[], None]] = None,
        on_break_start: Optional[Callable[[], None]] = None,
        on_break_finish: Optional[Callable[[], None]] = None,
    ):
        self.preset = preset
        self.flowtime = flowtime
        self.on_tick = on_tick
        self.on_finish = on_finish
        self.on_break_start = on_break_start
        self.on_break_finish = on_break_finish

        p = PRESETS.get(preset, PRESETS["Pomodoro"])
        self.focus_seconds: int = focus_seconds or p["focus"]
        self.break_seconds: int = break_seconds or p["break"]

        if not flowtime:
            self.focus_seconds = min(self.focus_seconds, MAX_DURATION_SECONDS)

        self._lock = threading.Lock()
        self._state = "idle"
        self._start_mono: float = 0.0
        self._elapsed: float = 0.0
        self._break_elapsed: float = 0.0
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

    @property
    def state(self) -> str:
        return self._state

    @property
    def elapsed(self) -> float:
        """Durasi berjalan pada fase fokus saat ini dalam detik."""
        with self._lock:
            if self._state == "running":
                return self._elapsed + (time.monotonic() - self._start_mono)
            return self._elapsed

    @property
    def remaining(self) -> float:
        """Sisa waktu dalam detik (selalu 0 untuk mode Flowtime)."""
        if self.flowtime:
            return 0.0
        return max(self.focus_seconds - self.elapsed, 0.0)

    def start(self) -> None:
        with self._lock:
            if self._state not in ("idle", "paused"):
                return
            self._stop_event.clear()
            self._start_mono = time.monotonic() - self._elapsed
            self._state = "running"
        self._thread = threading.Thread(target=self._run_focus, daemon=True)
        self._thread.start()

    def pause(self) -> None:
        with self._lock:
            if self._state != "running":
                return
            self._elapsed += time.monotonic() - self._start_mono
            self._state = "paused"
            self._stop_event.set()

    def resume(self) -> None:
        with self._lock:
            if self._state != "paused":
                return
            self._stop_event.clear()
            self._start_mono = time.monotonic() - self._elapsed
            self._state = "running"
        self._thread = threading.Thread(target=self._run_focus, daemon=True)
        self._thread.start()

    def reset(self) -> None:
        with self._lock:
            self._stop_event.set()
            self._state = "idle"
            self._elapsed = 0.0
            self._break_elapsed = 0.0
            self._start_mono = 0.0

    def finish_early(self) -> float:
        """Menghentikan sesi lebih awal dan mengembalikan durasi aktual."""
        actual = self.elapsed
        with self._lock:
            self._stop_event.set()
            self._elapsed = actual
            self._state = "finished"
        return actual

    def skip_break(self) -> None:
        with self._lock:
            if self._state == "breaking":
                self._stop_event.set()
                self._state = "idle"
                self._elapsed = 0.0
                self._break_elapsed = 0.0

    def _run_focus(self) -> None:
        tick_interval = 0.2

        while not self._stop_event.is_set():
            with self._lock:
                if self._state != "running":
                    break
                current_elapsed = self._elapsed + (time.monotonic() - self._start_mono)

            rem = max(self.focus_seconds - current_elapsed, 0.0) if not self.flowtime else 0.0

            if self.on_tick:
                try:
                    self.on_tick(current_elapsed, rem)
                except Exception:
                    pass

            if not self.flowtime and current_elapsed >= self.focus_seconds:
                with self._lock:
                    self._elapsed = current_elapsed
                    self._state = "finished"
                if self.on_finish:
                    try:
                        self.on_finish()
                    except Exception:
                        pass
                if self.break_seconds > 0:
                    self._run_break()
                return

            self._stop_event.wait(tick_interval)

    def _run_break(self) -> None:
        with self._lock:
            self._state = "breaking"
            self._break_elapsed = 0.0
            self._stop_event.clear()
        break_start = time.monotonic()

        if self.on_break_start:
            try:
                self.on_break_start()
            except Exception:
                pass

        tick_interval = 0.2
        while not self._stop_event.is_set():
            be = time.monotonic() - break_start
            with self._lock:
                self._break_elapsed = be

            if be >= self.break_seconds:
                with self._lock:
                    self._state = "idle"
                    self._elapsed = 0.0
                    self._break_elapsed = 0.0
                if self.on_break_finish:
                    try:
                        self.on_break_finish()
                    except Exception:
                        pass
                return

            self._stop_event.wait(tick_interval)
