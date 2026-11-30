"""Pembuatan dan pemutaran audio chime lokal tanpa dependensi eksternal."""

import math
import pathlib
import struct
import subprocess
import sys
import threading
import wave

# Gunakan sys._MEIPASS saat aplikasi dijalankan sebagai bundle PyInstaller
if getattr(sys, "frozen", False):
    _BASE = pathlib.Path(sys._MEIPASS)  # type: ignore[attr-defined]
else:
    _BASE = pathlib.Path(__file__).resolve().parent.parent

ASSET_DIR = _BASE / "assets"
CHIME_PATH = ASSET_DIR / "chime.wav"


def _generate_chime() -> None:
    """Membuat file chime.wav sederhana jika belum tersedia."""
    if CHIME_PATH.exists():
        return
    ASSET_DIR.mkdir(parents=True, exist_ok=True)

    framerate = 44100
    amplitude = 24000
    tones = [(880, 0.15), (1047, 0.20), (784, 0.30)]
    all_frames = bytearray()

    for freq, duration in tones:
        n = int(framerate * duration)
        fade = max(1, n // 10)
        for i in range(n):
            t = i / framerate
            env = 1.0
            if i < fade:
                env = i / fade
            elif i > n - fade:
                env = (n - i) / fade
            val = int(amplitude * env * math.sin(2 * math.pi * freq * t))
            val = max(-32768, min(32767, val))
            all_frames += struct.pack("<h", val)

    with wave.open(str(CHIME_PATH), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(framerate)
        wf.writeframes(bytes(all_frames))


def play_chime() -> None:
    """Memutar chime secara non-blocking pada thread terpisah."""
    _generate_chime()

    def _play() -> None:
        try:
            if sys.platform == "win32":
                import winsound
                winsound.PlaySound(str(CHIME_PATH), winsound.SND_FILENAME | winsound.SND_ASYNC)
            elif sys.platform == "darwin":
                subprocess.Popen(
                    ["afplay", str(CHIME_PATH)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            else:
                for cmd in [["paplay", str(CHIME_PATH)], ["aplay", str(CHIME_PATH)]]:
                    try:
                        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        break
                    except FileNotFoundError:
                        continue
        except Exception:
            pass

    threading.Thread(target=_play, daemon=True).start()


def ensure_chime_exists() -> None:
    """Memastikan aset chime.wav tersedia saat aplikasi dimulai."""
    _generate_chime()
