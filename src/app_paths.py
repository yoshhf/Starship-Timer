"""Resolusi path aset dan helper platform saat berjalan dari source maupun bundle."""

import pathlib
import sys


def app_root() -> pathlib.Path:
    """Folder akar aplikasi (folder bundle saat frozen, folder proyek saat source)."""
    if getattr(sys, "frozen", False):
        return pathlib.Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return pathlib.Path(__file__).resolve().parent.parent


def assets_dir() -> pathlib.Path:
    return app_root() / "assets"


def asset_path(name: str) -> pathlib.Path:
    return assets_dir() / name


def set_windows_taskbar_id(app_id: str = "Starship.Timer.1") -> None:
    """Menyatukan ikon taskbar Windows dengan ikon aplikasi (bukan ikon python.exe)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass
