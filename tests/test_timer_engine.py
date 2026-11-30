"""Unit test untuk modul timer_engine."""

import pathlib
import sys
import threading
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

from timer_engine import PRESETS, TimerEngine


class TestTimerEngineCountdown(unittest.TestCase):
    def test_start_and_finish(self):
        finished = threading.Event()
        ticks = []

        engine = TimerEngine(
            preset="Pomodoro",
            focus_seconds=1,
            on_tick=lambda e, r: ticks.append(r),
            on_finish=lambda: finished.set(),
        )
        engine.start()
        finished.wait(timeout=3)
        self.assertTrue(finished.is_set(), "on_finish tidak terpanggil")
        self.assertGreater(len(ticks), 0)
        self.assertAlmostEqual(ticks[-1], 0, delta=0.3)

    def test_pause_stops_elapsed(self):
        engine = TimerEngine(preset="Pomodoro", focus_seconds=10)
        t = threading.Thread(target=engine.start, daemon=True)
        t.start()
        time.sleep(0.3)

        engine.pause()
        elapsed_at_pause = engine.elapsed
        time.sleep(0.4)
        elapsed_after_wait = engine.elapsed

        self.assertAlmostEqual(elapsed_at_pause, elapsed_after_wait, delta=0.05)
        engine.reset()

    def test_resume_continues(self):
        finished = threading.Event()
        engine = TimerEngine(
            preset="Pomodoro",
            focus_seconds=1,
            on_finish=lambda: finished.set(),
        )
        t = threading.Thread(target=engine.start, daemon=True)
        t.start()
        time.sleep(0.2)
        engine.pause()
        time.sleep(0.1)
        engine.resume()
        finished.wait(timeout=3)
        self.assertTrue(finished.is_set())

    def test_finish_early_returns_actual(self):
        engine = TimerEngine(preset="Pomodoro", focus_seconds=60)
        t = threading.Thread(target=engine.start, daemon=True)
        t.start()
        time.sleep(0.3)
        actual = engine.finish_early()
        self.assertGreater(actual, 0.0)
        self.assertLess(actual, 60.0)

    def test_reset_goes_to_idle(self):
        engine = TimerEngine(preset="Pomodoro", focus_seconds=10)
        t = threading.Thread(target=engine.start, daemon=True)
        t.start()
        time.sleep(0.2)
        engine.reset()
        self.assertEqual(engine.state, "idle")
        self.assertAlmostEqual(engine.elapsed, 0.0, delta=0.05)


class TestTimerEngineFlowtime(unittest.TestCase):
    def test_flowtime_counts_up(self):
        ticks = []
        engine = TimerEngine(
            preset="Flowtime",
            flowtime=True,
            on_tick=lambda e, r: ticks.append((e, r)),
        )
        t = threading.Thread(target=engine.start, daemon=True)
        t.start()
        time.sleep(0.5)
        engine.reset()

        self.assertTrue(any(r == 0.0 for _, r in ticks))
        elapsed_vals = [e for e, _ in ticks]
        self.assertGreater(elapsed_vals[-1], 0.0)

    def test_flowtime_no_auto_finish(self):
        finished = threading.Event()
        engine = TimerEngine(
            preset="Flowtime",
            flowtime=True,
            on_finish=lambda: finished.set(),
        )
        t = threading.Thread(target=engine.start, daemon=True)
        t.start()
        time.sleep(0.5)
        engine.reset()
        self.assertFalse(finished.is_set())


class TestPresets(unittest.TestCase):
    def test_all_presets_exist(self):
        for name in ("Pomodoro", "Deep Work", "Long Focus", "Custom", "Flowtime"):
            self.assertIn(name, PRESETS)

    def test_pomodoro_durations(self):
        self.assertEqual(PRESETS["Pomodoro"]["focus"], 25 * 60)
        self.assertEqual(PRESETS["Pomodoro"]["break"], 5 * 60)


if __name__ == "__main__":
    unittest.main()
