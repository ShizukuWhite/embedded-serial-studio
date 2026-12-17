"""Qt application bootstrap and global presentation settings."""

from __future__ import annotations

import logging
from pathlib import Path
import sys

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication

from embedded_serial_studio.ui.main_window import MainWindow
from embedded_serial_studio.build_info import APP_NAME, APP_VERSION, ORGANIZATION


def resource_path(relative: str) -> Path:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return root / relative


def application_font() -> QFont:
    preferred = ["Microsoft YaHei UI", "Segoe UI Variable Text", "Segoe UI", "Noto Sans CJK SC", "Arial"]
    font = QFont(); font.setFamilies(preferred); font.setPointSizeF(9.5)
    font.setStyleStrategy(QFont.PreferAntialias)
    return font


def dark_style() -> str:
    from embedded_serial_studio.ui.theme import stylesheet
    return stylesheet(True)


def run() -> int:
    QCoreApplication.setOrganizationName(ORGANIZATION)
    QCoreApplication.setApplicationName(APP_NAME)
    QCoreApplication.setApplicationVersion(APP_VERSION)
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(resource_path("resources/app.svg"))))
    app.setStyle("Fusion"); app.setFont(application_font())
    log_dir = Path.home() / ".embedded_serial_studio" / "logs"; log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[logging.FileHandler(log_dir / "application.log", encoding="utf-8"), logging.StreamHandler()])
    if "--self-test" in sys.argv:
        from tempfile import TemporaryDirectory
        from embedded_serial_studio.config import ConfigManager
        with TemporaryDirectory() as sandbox:
            window = MainWindow(ConfigManager(Path(sandbox)))
            try:
                window.show()
                window.tabs.setCurrentWidget(window.inspector)
                window.inspector.show_example()
                app.processEvents()
                window.rtu.simulate()
                window.replay.demo()
                window.replay.tick()
                valid=(window.inspector.total==1 and window.inspector.detail.rowCount()==3
                       and window.rtu.rows==[(0,100),(1,101)] and window.replay.frames.total>=1
                       and window.toolbox.values.get('float32')=='1.0')
                return 0 if valid else 2
            finally:
                window.close()
    window = MainWindow(); window.show()
    return app.exec()
