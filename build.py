"""Skrip build PyInstaller untuk menghasilkan executable Starship-Timer."""

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
ASSETS_DIR = ROOT / "assets"
CHIME_WAV = ASSETS_DIR / "chime.wav"
ICON_ICO = ASSETS_DIR / "icon.ico"

if not CHIME_WAV.exists():
    sys.path.insert(0, str(ROOT / "src"))
    from sound_manager import ensure_chime_exists
    ensure_chime_exists()

SEP = ";" if sys.platform == "win32" else ":"

cmd = [
    sys.executable, "-m", "PyInstaller",
    "--noconfirm",
    "--onefile",
    "--windowed",
    "--name", "Starship-Timer",
    "--add-data", f"{CHIME_WAV}{SEP}assets",
]

if ICON_ICO.exists():
    cmd += ["--add-data", f"{ICON_ICO}{SEP}assets", "--icon", str(ICON_ICO)]

cmd += [
    "--paths", str(ROOT / "src"),
    str(ROOT / "main.py"),
]

print("Menjalankan:", " ".join(cmd))
result = subprocess.run(cmd, cwd=ROOT)
if result.returncode == 0:
    dist = ROOT / "dist" / ("Starship-Timer.exe" if sys.platform == "win32" else "Starship-Timer")
    print(f"\nBuild berhasil: {dist}")
else:
    print("\nBuild gagal. Periksa log di atas.")
    sys.exit(result.returncode)
