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
PRE_BREAK_SECONDS = 10
TICK_INTERVAL = 0.2


class TimerEngine:
    """Pengatur siklus timer: idle -> running -> paused -> finished -> pre_break -> breaking."""

    def __init__(
        self,
        preset: str = "Pomodoro",
        focus_seconds: int = 0,
        break_seconds: int = 0,
        flowtime: bool = False,
        pre_break_seconds: float = PRE_BREAK_SECONDS,
        on_tick: Optional[Callable[[float, float], None]] = None,
        on_finish: Optional[Callable[[], None]] = None,
        on_pre_break_tick: Optional[Callable[[float], None]] = None,
        on_break_start: Optional[Callable[[], None]] = None,
        on_break_tick: Optional[Callable[[float], None]] = None,
        on_break_finish: Optional[Callable[[], None]] = None,
    ):
        self.preset = preset
        self.flowtime = flowtime
        self.pre_break_seconds = max(0.0, float(pre_break_seconds))
        self.on_tick = on_tick
        self.on_finish = on_finish
        self.on_pre_break_tick = on_pre_break_tick
        self.on_break_start = on_break_start
        self.on_break_tick = on_break_tick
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
        self._pre_break_remaining: float = self.pre_break_seconds
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        # Token generasi untuk mencegah dua thread timer berjalan bersamaan.
        self._run_token = 0

    @property
    def state(self) -> str:
        return self._state

    @property
    def elapsed(self) -> float:
        """Durasi berjalan pada fase fokus saat ini dalam detik."""
        with self._lock:
            if self._state == "running":
                # _start_mono adalah titik origin virtual (monotonic - elapsed),
                # sehingga elapsed absolut = sekarang - origin.
                return time.monotonic() - self._start_mono
            return self._elapsed

    @property
    def remaining(self) -> float:
        """Sisa waktu fokus dalam detik (selalu 0 untuk mode Flowtime)."""
        if self.flowtime:
            return 0.0
        return max(self.focus_seconds - self.elapsed, 0.0)

    @property
    def pre_break_remaining(self) -> float:
        """Sisa hitung mundur sebelum istirahat dimulai."""
        with self._lock:
            return self._pre_break_remaining

    @property
    def break_remaining(self) -> float:
        """Sisa waktu istirahat dalam detik."""
        with self._lock:
            if self._state != "breaking":
                return 0.0
            return max(self.break_seconds - self._break_elapsed, 0.0)

    def start(self) -> None:
        with self._lock:
            if self._state not in ("idle", "paused"):
                return
            self._stop_event.clear()
            self._start_mono = time.monotonic() - self._elapsed
            self._state = "running"
            self._run_token += 1
            token = self._run_token
        self._thread = threading.Thread(target=self._run_focus, args=(token,), daemon=True)
        self._thread.start()

    def pause(self) -> None:
        with self._lock:
            if self._state != "running":
                return
            # _start_mono adalah titik mulai virtual, jadi elapsed absolut (bukan ditambah)
            self._elapsed = time.monotonic() - self._start_mono
            self._state = "paused"
            self._stop_event.set()

    def resume(self) -> None:
        with self._lock:
            if self._state != "paused":
                return
            self._stop_event.clear()
            self._start_mono = time.monotonic() - self._elapsed
            self._state = "running"
            self._run_token += 1
            token = self._run_token
        self._thread = threading.Thread(target=self._run_focus, args=(token,), daemon=True)
        self._thread.start()

    def reset(self) -> None:
        with self._lock:
            self._stop_event.set()
            self._state = "idle"
            self._elapsed = 0.0
            self._break_elapsed = 0.0
            self._pre_break_remaining = self.pre_break_seconds
            self._start_mono = 0.0
            self._run_token += 1

    def finish_early(self) -> float:
        """Menghentikan sesi lebih awal dan mengembalikan durasi aktual."""
        actual = self.elapsed
        with self._lock:
            self._stop_event.set()
            self._elapsed = actual
            self._state = "finished"
            self._run_token += 1
        return actual

    def skip_break(self) -> None:
        """Melewati hitung mundur/istirahat dan kembali ke idle."""
        with self._lock:
            if self._state not in ("pre_break", "breaking"):
                return
            self._stop_event.set()
            self._state = "idle"
            self._elapsed = 0.0
            self._break_elapsed = 0.0
            self._pre_break_remaining = self.pre_break_seconds
            self._run_token += 1

    @staticmethod
    def _emit(callback, *args) -> None:
        if callback is None:
            return
        try:
            callback(*args)
        except Exception:
            pass

    def _run_focus(self, token: int) -> None:
        while not self._stop_event.is_set():
            with self._lock:
                if self._state != "running" or token != self._run_token:
                    return
                current_elapsed = time.monotonic() - self._start_mono

            rem = 0.0 if self.flowtime else max(self.focus_seconds - current_elapsed, 0.0)
            self._emit(self.on_tick, current_elapsed, rem)

            if not self.flowtime and current_elapsed >= self.focus_seconds:
                with self._lock:
                    if token != self._run_token:
                        return
                    self._elapsed = self.focus_seconds
                    self._state = "finished"
                self._emit(self.on_finish)
                if self.break_seconds > 0 and not self._stop_event.is_set():
                    self._run_pre_break(token)
                return

            self._stop_event.wait(TICK_INTERVAL)

    def _run_pre_break(self, token: int) -> None:
        """Hitung mundur singkat sebelum istirahat dimulai."""
        with self._lock:
            if self._state != "finished" or token != self._run_token:
                return
            self._state = "pre_break"
            self._pre_break_remaining = self.pre_break_seconds

        start = time.monotonic()
        while True:
            with self._lock:
                if self._state != "pre_break" or token != self._run_token:
                    return
                remaining = max(self.pre_break_seconds - (time.monotonic() - start), 0.0)
                self._pre_break_remaining = remaining

            self._emit(self.on_pre_break_tick, remaining)
            if remaining <= 0:
                break
            if self._stop_event.wait(min(TICK_INTERVAL, max(remaining, 0.05))):
                return

        self._run_break(token)

    def _run_break(self, token: int) -> None:
        with self._lock:
            if self._state != "pre_break" or token != self._run_token:
                return
            self._state = "breaking"
            self._break_elapsed = 0.0

        start = time.monotonic()
        self._emit(self.on_break_start)

        while True:
            with self._lock:
                if self._state != "breaking" or token != self._run_token:
                    return
                elapsed = time.monotonic() - start
                self._break_elapsed = elapsed
                remaining = max(self.break_seconds - elapsed, 0.0)

            self._emit(self.on_break_tick, remaining)
            if remaining <= 0:
                break
            if self._stop_event.wait(TICK_INTERVAL):
                return

        with self._lock:
            self._state = "idle"
            self._elapsed = 0.0
            self._break_elapsed = 0.0
            self._pre_break_remaining = self.pre_break_seconds
            self._run_token += 1
        self._emit(self.on_break_finish)
