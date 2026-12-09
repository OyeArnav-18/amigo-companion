"""Qt's offscreen Windows platform does not enumerate system fonts itself."""
import os
from pathlib import Path

from PySide6.QtGui import QFontDatabase


def ensure_fonts() -> None:
    if os.name == "nt" and "Segoe UI" not in QFontDatabase.families():
        directory = Path(os.getenv("SystemRoot", "C:/Windows")) / "Fonts"
        for filename in ("segoeui.ttf", "segoeuib.ttf"):
            path = directory / filename
            if path.is_file():
                QFontDatabase.addApplicationFont(str(path))
