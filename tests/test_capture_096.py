import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from embedded_serial_studio.config import ConfigManager
from embedded_serial_studio.models import MessageDirection, SerialMessage
from embedded_serial_studio.ui.capture import RecentTraffic, export_recent
from embedded_serial_studio.ui.main_window import MainWindow
from embedded_serial_studio.ui.replay import record


class CaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name)
        self.w = MainWindow(ConfigManager(self.path))
        self.addCleanup(self.w.close)
        self.stamp = datetime.now().replace(microsecond=123000)

    def traffic(self):
        for direction, port, raw in [('RX', 'COM3', b'\x00\xff'), ('TX', 'COM7', b'AB')]:
            self.w._receive_batcher.add(SerialMessage(self.stamp, MessageDirection(direction), raw, port))

    def test_record_export_and_play(self):
        capture = self.path / 'capture.jsonl'
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(capture), '')):
            self.w.log_menu.actions()[0].trigger()
        self.traffic()
        self.w.stop_recording.trigger()
        events = list(map(record, capture.read_text('utf8').splitlines()))
        self.assertEqual(events, [(self.stamp, 'COM3', 'RX', b'\x00\xff'),
                                  (self.stamp, 'COM7', 'TX', b'AB')])
        copy = self.path / 'copy.jsonl'
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(copy), '')):
            self.w.log_menu.actions()[2].trigger()
        self.assertEqual(copy.read_bytes(), capture.read_bytes())
        with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(copy), '')):
            self.w.log_menu.actions()[3].trigger()
        self.assertIs(self.w.tabs.currentWidget(), self.w.replay)
        self.w.replay.tick()
        self.assertEqual(self.w.replay.count, 2)
        self.assertIn('COM7  TX  41 42', self.w.replay.log.toPlainText())
        self.assertEqual(len(self.w.recent.events), 2)

    def test_text_export_and_clear(self):
        self.traffic()
        path = self.path / 'traffic.txt'
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(path), '')):
            export_recent(self.w)
        self.assertIn('[COM3] RX 00 FF', path.read_text('utf8'))
        self.w.terminal.clear()
        self.assertFalse(self.w.recent.events)

    def test_recent_limits(self):
        history = RecentTraffic()
        for _ in range(10002):
            history.append(SerialMessage(self.stamp, MessageDirection.RX, b'x'))
        self.assertEqual(len(history.events), 10000)
        history.append(SerialMessage(self.stamp, MessageDirection.RX, bytes(4194304)))
        self.assertEqual(len(history.events), 1)

    def test_help_menu_requires_explicit_github_selection(self):
        self.w.translator.set_language('zh_CN')
        with patch('PySide6.QtGui.QDesktopServices.openUrl', return_value=True) as open_url:
            self.w.show()
            self.app.processEvents()
            bar = self.w.menuBar()
            menu = self.w.help_menu
            action = self.w.github_action
            self.assertEqual(action.text(), "在 GitHub 上查看项目")
            QTest.mouseClick(bar, Qt.LeftButton, pos=bar.actionGeometry(menu.menuAction()).center())
            self.assertTrue(menu.isVisible())
            open_url.assert_not_called()
            QTest.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(action).center())
            open_url.assert_called_once()
            self.assertEqual(open_url.call_args.args[0].toString(),
                             'https://github.com/ShizukuWhite/embedded-serial-studio')
        self.w.translator.set_language("en")
        self.assertEqual(action.text(), "View project on GitHub")

    def test_editor_bounds(self):
        self.w.translator.set_language("zh_CN")
        self.w.show()
        auto, protocol = self.w.auto_response, self.w.protocol_designer
        for page, table, add in [(auto, auto.table, auto.add_rule),
                                 (protocol, protocol.fields, protocol.add_field)]:
            self.w.tabs.setCurrentWidget(page)
            add()
            add()
            self.app.processEvents()
            for col in range(table.columnCount()):
                editor = table.cellWidget(0, col)
                if editor:
                    self.assertTrue(table.visualRect(table.model().index(0, col)).contains(editor.geometry()))
