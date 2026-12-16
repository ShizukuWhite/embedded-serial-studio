import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QFontDialog

from embedded_serial_studio.config import AppSettings, ConfigManager
from embedded_serial_studio.models import MessageDirection, SerialMessage
from embedded_serial_studio.response import AutoResponseRule
from embedded_serial_studio.ui.main_window import MainWindow


class InteractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.w = MainWindow(ConfigManager(Path(root.name)))
        self.addCleanup(self.w.close)
        self.w.translator.set_language('zh_CN')
        self.w.show()

    def test_layout_and_rule_selection(self):
        page = self.w.auto_response
        self.w.tabs.setCurrentWidget(page)
        page.set_rules([AutoResponseRule(match_pattern='PING', response='PONG'),
                        AutoResponseRule(match_pattern='A', response='B')])
        page.table.setCurrentCell(1, 1)
        page.reply.setText('C')
        page.reply.editingFinished.emit()
        page.delay.setValue(300)
        page.match_type.setCurrentIndex(1)
        page.table.item(0, 0).setCheckState(Qt.Unchecked)
        for width in (1100, 1920, 1000):
            self.w.resize(width, 760)
            self.app.processEvents()
            self.assertEqual(page.wide, width == 1920)
            self.assertEqual(page.table.horizontalScrollBar().maximum(), 0)
            self.assertTrue(page.editor.isVisible())
            self.assertEqual(page.reply.text(), 'C')
        self.w.translator.set_language('en')
        rules = page.rules()
        self.assertFalse(rules[0].enabled)
        self.assertEqual(rules[0].response, 'PONG')
        self.assertEqual(rules[1].match_type, 'Contains')
        self.assertEqual(rules[1].delay_ms, 300)
        self.assertEqual(self.w.response_engine.rules[1].response, 'C')
        page.remove_selected()
        self.assertEqual(page.reply.text(), 'PONG')
        page.remove_selected()
        self.assertFalse(page.entries)
        self.assertTrue(page.empty.isVisible())

    def test_monitor_font_and_history(self):
        term = self.w.terminal
        self.assertEqual(term.output.font().pointSize(), 12)
        self.w.recent.append(SerialMessage(datetime.now(), MessageDirection.RX, b'abc'))
        term.switch_display_source(1)
        with patch.object(QFontDialog, 'getFont', return_value=(True, QFont('Consolas', 15))):
            term.font_button.click()
        term.switch_display_source(term.ALL_PORTS)
        self.assertEqual(len(self.w.recent.events), 1)
        self.assertEqual(term.output.document().defaultFont().pointSize(), 15)
        settings = AppSettings.from_dict(self.w._collect_settings().to_dict())
        term.apply_font('')
        self.w._apply_settings(settings)
        self.assertEqual(term.output.font().pointSize(), 15)
        term.clear()
        self.assertEqual(len(self.w.recent.events), 0)

    def test_protocol_link_and_applied_config(self):
        page = self.w.inspector
        page.edit_protocol.click()
        self.assertIs(self.w.tabs.currentWidget(), self.w.protocol_designer)
        self.w.protocol_designer.header_edit.setText('A5 5A')
        self.assertTrue(self.w.protocol_designer.validate_and_apply())
        page.show_example()
        self.assertIn('A5 5A', page.summary.text())
        self.assertEqual(page.total, 1)
        self.assertEqual(page.errors, 0)

    def test_rtu_port_and_function(self):
        self.w._add_listener()
        self.w._add_listener()
        page = self.w.rtu
        page.target.setCurrentIndex(0)
        page.target.activated.emit(0)
        self.assertEqual(page.slot, page.target.currentData())
        self.assertEqual(self.w.inspector.slot, page.slot)
        page.simulate()
        self.assertEqual(page.rows, [(0, 100), (1, 101)])
        page.fn.setCurrentIndex(page.fn.findData(16))
        page.words.setText('1 2 3')
        self.assertEqual(page.write_count.text(), '3')
        self.assertTrue(page.tx.text().startswith('01 10 00 00 00 03'))
        self.assertEqual(page.count.value(), 2)
