import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication

from embedded_serial_studio.config import AppSettings
from embedded_serial_studio.serial_comm import SerialConfig
from embedded_serial_studio.serial_comm.serial_manager import PortInfo
from embedded_serial_studio.ui.main_window import MainWindow
from embedded_serial_studio.ui.terminal_widget import TerminalWidget


class SourceSwitchingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_window(self):
        config = Mock()
        config.load.return_value = AppSettings(language="zh_CN", log_enabled=False)
        managers = []

        def make_manager():
            manager = Mock()
            manager.is_connected = False
            manager.port = ""
            manager.scan_ports.return_value = [PortInfo("COM9", ""), PortInfo("COM10", "")]
            managers.append(manager)
            return manager

        patcher = patch("embedded_serial_studio.ui.main_window.SerialManager")
        serial_class = patcher.start()
        self.addCleanup(patcher.stop)
        serial_class.side_effect = make_manager
        serial_class.scan_ports.return_value = [PortInfo("COM9", ""), PortInfo("COM10", "")]
        window = MainWindow(config)
        self.addCleanup(window.close)
        slot_a = window._add_listener(SerialConfig("COM9"))
        slot_b = window._add_listener(SerialConfig("COM10"))
        for manager, port in zip(managers, ("COM9", "COM10")):
            manager.port = port
            manager.is_connected = True
        window.logger.write = Mock(return_value=True)
        return window, managers, slot_a, slot_b

    def test_left_selection_filters_monitor_but_logs_all_ports(self):
        window, _managers, a, b = self.make_window()
        window.connection_tabs.setCurrentWidget(window.serial_panels[a])
        self.assertEqual(window.terminal.input_source_combo.currentData(), a)
        self.assertEqual(window.terminal.send_target_combo.currentData(), a)
        self.assertEqual(window.terminal_emulator.input_source_combo.currentData(), a)
        window._received(b"A_ONLY", a)
        window._received(b"B_ONLY", b)
        window._flush_pending_messages()
        window.terminal.flush()
        self.assertIn("A_ONLY", window.terminal.output.toPlainText())
        self.assertNotIn("B_ONLY", window.terminal.output.toPlainText())
        self.assertEqual([call.args[0].raw_data for call in window.logger.write.call_args_list],
                         [b"A_ONLY", b"B_ONLY"])

        window.connection_tabs.setCurrentWidget(window.serial_panels[b])
        self.assertEqual(window.terminal.output.toPlainText(), "")
        window._received(b"A_AGAIN", a)
        window._received(b"B_AGAIN", b)
        window._flush_pending_messages()
        window.terminal.flush()
        self.assertIn("B_AGAIN", window.terminal.output.toPlainText())
        self.assertNotIn("A_AGAIN", window.terminal.output.toPlainText())
        window.connection_tabs.setCurrentWidget(window.serial_panels[a])
        self.assertIn("A_ONLY", window.terminal.output.toPlainText())
        self.assertNotIn("B_AGAIN", window.terminal.output.toPlainText())
        self.assertNotIn("A_AGAIN", window.terminal.output.toPlainText())

    def test_switch_flushes_undisplayed_batch_to_log_before_source_change(self):
        window, _managers, a, b = self.make_window()
        window.connection_tabs.setCurrentWidget(window.serial_panels[a])
        window._received(b"pending_a", a)
        window._received(b"pending_b", b)
        window.connection_tabs.setCurrentWidget(window.serial_panels[b])
        self.assertEqual([call.args[0].raw_data for call in window.logger.write.call_args_list],
                         [b"pending_a", b"pending_b"])
        window.terminal.flush()
        self.assertNotIn("pending_a", window.terminal.output.toPlainText())

    def test_display_history_is_bounded_when_many_sources_are_visited(self):
        widget = TerminalWidget()
        self.addCleanup(widget.close)
        evictions = []
        widget.source_history_evicted.connect(lambda: evictions.append(True))
        widget.switch_display_source(0)
        widget.output.appendPlainText("old visible history")
        for source in range(1, widget.MAX_SOURCE_DOCUMENTS + 1):
            widget.switch_display_source(source)
        self.assertLessEqual(len(widget._source_documents), widget.MAX_SOURCE_DOCUMENTS)
        self.assertNotIn(0, widget._source_documents)
        self.assertEqual(evictions, [True])

    def test_right_selectors_follow_left_and_all_ports_mode_combines_data(self):
        window, _managers, a, b = self.make_window()
        window.terminal.send_target_combo.setCurrentIndex(window.terminal.send_target_combo.findData(a))
        self.assertIs(window.connection_tabs.currentWidget(), window.serial_panels[a])
        window.terminal_emulator.input_source_combo.setCurrentIndex(window.terminal_emulator.input_source_combo.findData(b))
        self.assertIs(window.connection_tabs.currentWidget(), window.serial_panels[b])
        self.assertEqual(window.terminal.input_source_combo.currentData(), b)
        self.assertEqual(window.oscilloscope.input_source_combo.currentData(), b)
        source = window.terminal.input_source_combo
        source.setCurrentIndex(source.findData(TerminalWidget.ALL_PORTS))
        window._received(b"ONE", a)
        window._received(b"TWO", b)
        window._flush_pending_messages()
        window.terminal.flush()
        self.assertIn("ONE", window.terminal.output.toPlainText())
        self.assertIn("TWO", window.terminal.output.toPlainText())

    def test_reconnect_does_not_change_explicit_source_or_periodic_target(self):
        window, managers, a, b = self.make_window()
        window.connection_tabs.setCurrentWidget(window.serial_panels[a])
        window.terminal.timed_check.setChecked(True)
        window.connection_tabs.setCurrentWidget(window.serial_panels[b])
        self.assertFalse(window.terminal.timed_check.isChecked())
        managers[a].is_connected = True
        window._connected("COM9", a)
        self.assertIs(window.connection_tabs.currentWidget(), window.serial_panels[b])
        self.assertEqual(window.terminal.input_source_combo.currentData(), b)


if __name__ == "__main__":
    unittest.main()
