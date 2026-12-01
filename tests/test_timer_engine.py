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


class TestTimerEnginePauseResume(unittest.TestCase):
    def test_pause_keeps_elapsed_and_resume_does_not_jump(self):
        engine = TimerEngine(preset="Pomodoro", focus_seconds=30)
        engine.start()
        time.sleep(0.4)
        engine.pause()
        paused_elapsed = engine.elapsed

        time.sleep(0.3)
        self.assertAlmostEqual(engine.elapsed, paused_elapsed, delta=0.05)

        engine.resume()
        time.sleep(0.05)
        # Waktu tidak boleh melonjak ke durasi sebenarnya saat resume.
        self.assertAlmostEqual(engine.elapsed, paused_elapsed, delta=0.15)
        engine.reset()

    def test_double_pause_resume_stays_consistent(self):
        engine = TimerEngine(preset="Pomodoro", focus_seconds=60)
        engine.start()
        time.sleep(0.2)
        engine.pause()
        first = engine.elapsed
        time.sleep(0.1)
        engine.resume()
        time.sleep(0.2)
        engine.pause()
        second = engine.elapsed
        self.assertGreaterEqual(second, first)
        self.assertLess(second - first, 1.0)
        engine.reset()


class TestTimerEngineBreakCycle(unittest.TestCase):
    def test_pre_break_countdown_then_break(self):
        events = []
        done = threading.Event()

        def _finish_break():
            events.append("break_done")
            done.set()

        engine = TimerEngine(
            preset="Pomodoro",
            focus_seconds=1,
            break_seconds=1,
            pre_break_seconds=0.2,
            on_finish=lambda: events.append("finish"),
            on_pre_break_tick=lambda r: events.append("pre"),
            on_break_start=lambda: events.append("break_start"),
            on_break_finish=_finish_break,
        )
        engine.start()

        self.assertTrue(done.wait(timeout=5), "siklus istirahat tidak selesai")
        self.assertEqual(events[0], "finish")
        self.assertIn("pre", events)
        self.assertIn("break_start", events)
        self.assertEqual(events[-1], "break_done")
        self.assertEqual(engine.state, "idle")

    def test_skip_break_returns_to_idle(self):
        started = threading.Event()

        engine = TimerEngine(
            preset="Pomodoro",
            focus_seconds=1,
            break_seconds=30,
            pre_break_seconds=0.1,
            on_break_start=lambda: started.set(),
        )
        engine.start()
        self.assertTrue(started.wait(timeout=4))
        engine.skip_break()
        time.sleep(0.1)
        self.assertEqual(engine.state, "idle")


class TestPresets(unittest.TestCase):
    def test_all_presets_exist(self):
        for name in ("Pomodoro", "Deep Work", "Long Focus", "Custom", "Flowtime"):
            self.assertIn(name, PRESETS)

    def test_pomodoro_durations(self):
        self.assertEqual(PRESETS["Pomodoro"]["focus"], 25 * 60)
        self.assertEqual(PRESETS["Pomodoro"]["break"], 5 * 60)


if __name__ == "__main__":
    unittest.main()
