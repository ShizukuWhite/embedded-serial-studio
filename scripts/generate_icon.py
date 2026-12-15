"""Generate a multi-resolution Windows icon from the canonical SVG."""

from pathlib import Path
import sys

from PySide6.QtCore import QByteArray, QSize
from PySide6.QtGui import QGuiApplication, QIcon


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication([])
    root = Path(__file__).resolve().parents[1]
    source = root / "resources" / "app.svg"
    target = root / "resources" / "app.ico"
    icon = QIcon(str(source))
    image = icon.pixmap(QSize(256, 256)).toImage()
    if image.isNull() or not image.save(str(target), "ICO"):
        print("Failed to generate app.ico", file=sys.stderr); return 1
    print(target); return 0


if __name__ == "__main__": raise SystemExit(main())
