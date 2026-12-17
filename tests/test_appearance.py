"""Appearance, migration and responsive workspace regressions."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import Qt, QPoint, QPointF
from PySide6.QtTest import QTest
from PySide6.QtGui import QFont, QFontDatabase, QWheelEvent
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

    def drag(self, source, target, cancel=False):
        nav = self.window.nav
        button = nav.buttons[source]
        dest = button.mapFrom(nav, nav.buttons[target].geometry().center())
        QTest.mousePress(button, Qt.LeftButton, pos=button.rect().center())
        QTest.mouseMove(button, dest, 10)
        self.assertTrue(nav.indicator.isVisible())
        if cancel:
            QTest.keyClick(button, Qt.Key_Escape)
        QTest.mouseRelease(button, Qt.LeftButton, pos=dest)
        self.app.processEvents()
        self.assertFalse(nav.ghost.isVisible())

    def test_reorder_keeps_active_page_and_icons(self):
        w = self.window
        nav = w.nav
        self.drag(8, 1)
        self.assertIs(w.tabs.currentWidget(), w.terminal)
        self.assertEqual(nav.order[1], "toolbox")
        self.assertLess(nav.buttons[8].x(), nav.buttons[1].x())
        nav.buttons[8].click()
        self.assertIs(w.tabs.currentWidget(), w.toolbox)
        w.translator.set_language("zh_CN")
        self.assertEqual(nav.buttons[8].text(), "工具箱")
        self.config.save(w._collect_settings())
        self.assertEqual(self.config.load().navigation_order, nav.order)
        self.drag(8, 9)
        self.assertEqual(nav.order[-1], "toolbox")
        self.assertIs(w.tabs.currentWidget(), w.toolbox)

    def test_cancel_reset_and_unknown_keys(self):
        nav = self.window.nav
        initial = nav.order.copy()
        self.drag(1, 5, cancel=True)
        self.assertEqual(nav.order, initial)
        self.assertEqual(self.window.tabs.currentIndex(), 0)
        nav.restore_order(["plot", "other", "plot"])
        self.assertEqual(nav.order[0], "plot")
        self.assertEqual(len(nav.order), len(initial))
        nav.restore_order([])
        self.assertEqual(nav.order, initial)

    def test_monitor_ctrl_wheel(self):
        w = self.window
        output = w.terminal.output
        output.setPlainText("RX 00 01 02 03\n" * 200)
        self.app.processEvents()
        output.verticalScrollBar().setValue(0)

        def wheel(dy, modifiers=Qt.ControlModifier):
            event = QWheelEvent(QPointF(20, 20), QPointF(20, 20), QPoint(), QPoint(0, dy),
                                Qt.NoButton, modifiers, Qt.NoScrollPhase, False)
            self.app.sendEvent(output.viewport(), event)
            self.app.processEvents()

        wheel(-120, Qt.NoModifier)
        self.assertGreater(output.verticalScrollBar().value(), 0)
        self.assertEqual(output.font().pointSize(), 12)
        before = output.cursorRect().height()
        wheel(60)
        wheel(60)
        wheel(240)
        self.assertEqual(output.font().pointSize(), 15)
        self.assertGreater(output.cursorRect().height(), before)
        theme.apply(w, "Dark" if not theme.dark() else "Light")
        self.assertEqual(output.document().defaultFont().pointSize(), 15)
        wheel(-120)
        self.assertEqual(output.font().pointSize(), 14)
        self.assertEqual(w.tabs.currentIndex(), 0)
        self.assertEqual(w._collect_settings().monitor_font, w.terminal.monitor_font)
