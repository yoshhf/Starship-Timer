"""Titik masuk utama aplikasi Starship - Timer."""

import pathlib
import sys

# Pastikan folder src/ masuk ke path agar import konsisten saat dijalankan dari source maupun bundle
_SRC = pathlib.Path(__file__).resolve().parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from app_paths import set_windows_taskbar_id
from ui.main_window import MainWindow


def main() -> None:
    set_windows_taskbar_id()
    app = MainWindow()
    app.mainloop()


if __name__ == "__main__":
    main()
