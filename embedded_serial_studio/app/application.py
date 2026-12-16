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


DARK_STYLE = """
QWidget { background: #1b1e2b; color: #d8e0f2; font-size: 9pt; }
QLabel { background: transparent; }
QMainWindow, QDockWidget, QStatusBar { background: #171a24; }
QMenuBar { background: #171a24; border-bottom: 1px solid #30364a; padding: 2px; }
QMenuBar::item { background: transparent; padding: 6px 10px; border-radius: 4px; }
QMenuBar::item:selected, QMenu::item:selected { background: #30364a; color: #f3f6ff; }
QMenu { background: #202433; border: 1px solid #3a4259; padding: 5px; }
QMenu::item { padding: 7px 28px 7px 12px; border-radius: 4px; }
QToolTip { background: #272c3d; color: #eef2ff; border: 1px solid #4a5570; padding: 5px 7px; }

QLineEdit, QComboBox, QAbstractSpinBox, QPlainTextEdit, QTextEdit {
    background: #151823; color: #e4e9f7; border: 1px solid #3b435a;
    border-radius: 5px; padding: 5px 8px; selection-background-color: #5177b8;
}
QLineEdit:hover, QComboBox:hover, QAbstractSpinBox:hover { border-color: #56627f; }
QLineEdit:focus, QComboBox:focus, QAbstractSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus {
    border-color: #78a9ff; background: #171b27;
}
QLineEdit:disabled, QComboBox:disabled, QAbstractSpinBox:disabled { color: #717b96; background: #1c202d; border-color: #30364a; }
QComboBox { min-height: 22px; padding-right: 30px; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: top right; width: 27px; border-left: 1px solid #343b50; }
QComboBox::down-arrow { image: url(__CHEVRON_DOWN__); width: 12px; height: 12px; }
QComboBox QAbstractItemView { background: #202433; color: #e4e9f7; border: 1px solid #49536d; outline: 0; padding: 4px; selection-background-color: #334a70; }

QAbstractSpinBox { min-height: 22px; padding-right: 28px; }
QSpinBox::up-button, QDoubleSpinBox::up-button { subcontrol-origin: border; subcontrol-position: top right; width: 23px; background: #242938; border-left: 1px solid #343b50; border-bottom: 1px solid #343b50; border-top-right-radius: 4px; }
QSpinBox::down-button, QDoubleSpinBox::down-button { subcontrol-origin: border; subcontrol-position: bottom right; width: 23px; background: #242938; border-left: 1px solid #343b50; border-bottom-right-radius: 4px; }
QSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover { background: #30364a; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: url(__CHEVRON_UP__); width: 10px; height: 10px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: url(__CHEVRON_DOWN__); width: 10px; height: 10px; }

QCheckBox { spacing: 8px; background: transparent; padding: 2px 0; }
QCheckBox::indicator { width: 17px; height: 17px; border: 1px solid #59647f; border-radius: 4px; background: #141722; }
QCheckBox::indicator:hover { border-color: #82afff; background: #20283a; }
QCheckBox::indicator:checked { border-color: #78a9ff; background: #78a9ff; image: url(__CHECK__); }
QCheckBox::indicator:disabled { border-color: #34394b; background: #242735; }

QPushButton { background: #2a3042; color: #e1e7f5; border: 1px solid #46506a; border-radius: 5px; min-height: 25px; padding: 3px 10px; }
QPushButton:hover { background: #343b50; border-color: #63708f; color: #ffffff; }
QPushButton:pressed { background: #202536; border-color: #78a9ff; }
QPushButton:disabled { color: #707990; background: #222633; border-color: #30364a; }
QPushButton[accent="true"] { background: #3e68a8; border-color: #6797df; color: #ffffff; }
QPushButton[accent="true"]:hover { background: #4b78bc; border-color: #82afff; }

QTabWidget::pane { border: 1px solid #30364a; top: -1px; }
QTabBar::tab { background: #171a24; color: #9da8c1; border: 1px solid transparent; padding: 8px 12px; }
QTabBar::tab:hover { color: #e1e7f5; background: #222737; }
QTabBar::tab:selected { color: #f4f7ff; background: #252a3b; border-color: #30364a; border-bottom: 2px solid #78a9ff; }

QGroupBox { border: 1px solid #353c51; border-radius: 6px; margin-top: 12px; padding: 12px 8px 8px 8px; font-weight: 600; color: #c8d2e8; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 6px; background: #1b1e2b; }
QFrame#panel { background: #202433; border: 1px solid #353d52; border-radius: 7px; }
QLabel#responseStatus { background: #292f40; color: #aeb9d4; border: 1px solid #3e475f; border-radius: 9px; padding: 2px 9px; }
QLabel#responseStatus[running="true"] { background: #183b32; color: #9fe4c2; border-color: #2d6a58; }

QTableWidget { background: #171a24; alternate-background-color: #1d2130; gridline-color: #30364a; border: 1px solid #353c51; border-radius: 5px; }
QTableWidget::item { padding: 5px; border-bottom: 1px solid #282e3f; }
QTableWidget::item:selected { background: #30486e; color: #ffffff; }
QHeaderView::section { background: #252a3a; color: #b9c4dc; border: 0; border-right: 1px solid #343b50; border-bottom: 1px solid #414a62; padding: 7px 6px; font-weight: 600; }
QTableCornerButton::section { background: #252a3a; border: 0; border-right: 1px solid #343b50; border-bottom: 1px solid #414a62; }

QScrollBar:vertical { background: #171a24; width: 11px; margin: 0; }
QScrollBar::handle:vertical { background: #444e68; min-height: 28px; border-radius: 5px; margin: 2px; }
QScrollBar::handle:vertical:hover { background: #61708f; }
QScrollBar:horizontal { background: #171a24; height: 11px; margin: 0; }
QScrollBar::handle:horizontal { background: #444e68; min-width: 28px; border-radius: 5px; margin: 2px; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { background: none; border: none; }
QSplitter::handle { background: #30364a; }
QStatusBar { border-top: 1px solid #30364a; color: #aeb9d4; }
"""


def resource_path(relative: str) -> Path:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return root / relative


def application_font() -> QFont:
    preferred = ["Microsoft YaHei UI", "Segoe UI Variable Text", "Segoe UI", "Noto Sans CJK SC", "Arial"]
    font = QFont(); font.setFamilies(preferred); font.setPointSizeF(9.5)
    font.setStyleStrategy(QFont.PreferAntialias)
    return font


def dark_style() -> str:
    return (DARK_STYLE
            .replace("__CHECK__", resource_path("resources/check.svg").as_posix())
            .replace("__CHEVRON_DOWN__", resource_path("resources/chevron-down.svg").as_posix())
            .replace("__CHEVRON_UP__", resource_path("resources/chevron-up.svg").as_posix()))


def run() -> int:
    QCoreApplication.setOrganizationName(ORGANIZATION)
    QCoreApplication.setApplicationName(APP_NAME)
    QCoreApplication.setApplicationVersion(APP_VERSION)
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(resource_path("resources/app.svg"))))
    app.setStyle("Fusion"); app.setFont(application_font()); app.setStyleSheet(dark_style())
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
