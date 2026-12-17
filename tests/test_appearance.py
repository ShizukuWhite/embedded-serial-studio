"""Appearance, migration and responsive workspace regressions."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontDatabase
from embedded_serial_studio.app.application import application_font
from PySide6.QtWidgets import QApplication

from embedded_serial_studio.config import AppSettings, ConfigManager
from embedded_serial_studio.ui import theme
from embedded_serial_studio.ui.main_window import MainWindow
from embedded_serial_studio.ui.preferences import Preferences


class AppearanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

        # Qt offscreen on Windows has no platform fonts and measures every
        # character as a full em unless we register the actual UI fonts.
        cls.previous_font = cls.app.font()
        cls.font_ids = []
        if cls.app.platformName() == "offscreen":
            for name in ("msyh.ttc", "msyhbd.ttc", "consola.ttf", "segoeui.ttf"):
                path = Path("C:/Windows/Fonts") / name
                if path.is_file():
                    cls.font_ids.append(QFontDatabase.addApplicationFont(str(path)))
        cls.app.setFont(application_font())

    @classmethod
    def tearDownClass(cls):
        cls.app.setFont(cls.previous_font)
        for index in cls.font_ids:
            if index >= 0:
                QFontDatabase.removeApplicationFont(index)

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config = ConfigManager(Path(temp.name))
        self.window = MainWindow(self.config)
        self.addCleanup(self.window.close)
        self.window.show()
        self.app.processEvents()

    def test_old_profiles_follow_system(self):
        old = AppSettings.from_dict({"theme": "Dark", "monitor_font": "old"})
        self.assertEqual(old.theme, "System")
        self.assertEqual(old.monitor_font, "old")
        for mode in ("System", "Light", "Dark"):
            old.theme = mode
            self.assertEqual(AppSettings.from_dict(old.to_dict()).theme, mode)

    def test_cancel_and_save(self):
        window = self.window
        font = window.terminal.monitor_font
        dialog = Preferences(window)
        dialog.preview("Dark")
        self.assertTrue(theme.dark())
        window.terminal.apply_font(QFont("Consolas", 14).toString())
        dialog.reject()
        self.assertEqual(window.settings.theme, "System")
        self.assertEqual(window.terminal.monitor_font, font)
        dialog = Preferences(window)
        dialog.preview("Light")
        dialog.accept()
        self.assertFalse(theme.dark())
        self.config.save(window._collect_settings())
        self.assertEqual(self.config.load().theme, "Light")

    def test_system_change_ignored_for_manual_override(self):
        w = self.window
        w.settings.theme = "System"
        with patch.object(theme, "apply") as apply:
            w.system_theme_changed(Qt.ColorScheme.Dark)
            apply.assert_called_once_with(w, "System")
            w.settings.theme = "Light"
            w.system_theme_changed(Qt.ColorScheme.Dark)
            self.assertEqual(apply.call_count, 1)

    def test_compact_connections_and_navigation(self):
        w = self.window
        w.resize(840, 600)
        self.app.processEvents()
        w.nav.panel.click()
        self.assertTrue(w.drawer.isVisible())
        w.nav.buttons[3].click()
        self.assertIs(w.tabs.currentWidget(), w.auto_response)
        self.assertFalse(w.drawer.isVisible())
        w.resize(1220, 780)
        self.app.processEvents()
        self.assertTrue(w.connection_dock.isVisible())
        self.assertIsNotNone(w.connection_dock.widget().widget())

    def test_monitor_controls_align(self):
        w = self.window
        t = w.terminal
        for lang in ("zh_CN", "en"):
            w.translator.set_language(lang)
            for width in (900, 1180):
                w.resize(width, 720)
                self.app.processEvents()
                self.assertEqual(w.workspace.horizontalScrollBar().maximum(), 0)
                for widgets in ((t.input, t.send_button), (t.display_mode, t.input_source_combo,
                                t.rx_encoding, t.error_policy), (t.filter_edit, t.hide_edit, t.highlight_edit)):
                    centers = [item.geometry().center().y() for item in widgets]
                    self.assertLessEqual(max(centers) - min(centers), 1)
