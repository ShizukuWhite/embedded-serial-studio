from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication

from embedded_serial_studio.i18n import Translator
from embedded_serial_studio.logging_service.log_format import LogFormat, format_for_path
from embedded_serial_studio.serial_comm.serial_config import SerialConfig
from embedded_serial_studio.ui.main_window import MainWindow


class LogSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_select_log_uses_jsonl_path_and_format(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "capture.txt"
            window = SimpleNamespace(translator=Translator("en"), logger=Mock(),
                                     _system=Mock(), _error=Mock(), _flush_pending_messages=Mock())
            with patch("embedded_serial_studio.ui.main_window.QFileDialog.getSaveFileName",
                       return_value=(str(path), "Raw Bytes JSON Lines (*.jsonl)")):
                MainWindow._select_log(window)
            expected_path = path.with_suffix(".jsonl")
            window.logger.start.assert_called_once_with(expected_path, LogFormat.RAW_JSONL)
            self.assertIs(format_for_path(expected_path), LogFormat.RAW_JSONL)
            window._flush_pending_messages.assert_called_once_with()

    def test_select_log_normalizes_text_suffix_and_chinese_filters(self):
        QApplication.instance() or QApplication([])
        translator = Translator("zh_CN")
        self.assertEqual(translator.text("Text Log (*.txt)"), "文本日志 (*.txt)")
        self.assertEqual(translator.text("Raw Bytes JSON Lines (*.jsonl)"),
                         "原始字节 JSON Lines (*.jsonl)")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "capture.jsonl"
            window = SimpleNamespace(translator=Translator("en"), logger=Mock(),
                                     _system=Mock(), _error=Mock(), _flush_pending_messages=Mock())
            with patch("embedded_serial_studio.ui.main_window.QFileDialog.getSaveFileName",
                       return_value=(str(path), "Text Log (*.txt)")):
                MainWindow._select_log(window)
            window.logger.start.assert_called_once_with(path.with_suffix(".txt"), LogFormat.TEXT)

    def test_queue_error_is_localized_with_exact_rejection_counts(self):
        window = SimpleNamespace(
            translator=Translator("zh_CN"),
            logger=SimpleNamespace(rejected_counts=(2, 7), last_error_detail=""),
            _error=Mock(),
        )
        MainWindow._on_log_error(window, "queue_full")
        message = window._error.call_args.args[0]
        self.assertIn("2", message)
        self.assertIn("7", message)
        self.assertIn("拒收", message)

    def test_file_errors_are_localized_and_use_one_monitor_error_row(self):
        window = SimpleNamespace(
            translator=Translator("zh_CN"),
            logger=SimpleNamespace(rejected_counts=(0, 0), last_error_detail="disk unavailable"),
            _error=Mock(),
        )
        expected = {
            "open_failed": "无法打开日志：disk unavailable",
            "write_failed": "日志写入失败：disk unavailable",
            "shutdown_timeout": "日志关闭超时：disk unavailable",
        }
        for code, message in expected.items():
            with self.subTest(code=code):
                window._error.reset_mock()
                MainWindow._on_log_error(window, code)
                window._error.assert_called_once_with(message)

    def test_automatic_session_log_keeps_txt_default(self):
        with tempfile.TemporaryDirectory() as directory:
            logger = Mock()
            logger.path = None
            class SourceCombo:
                def currentData(self): return 0
                def findData(self, value): return value
                def setCurrentIndex(self, _index): pass
            primary_manager = SimpleNamespace(port="COM9", is_connected=True, scan_ports=lambda: [])
            secondary_manager = SimpleNamespace(port="COM10", is_connected=True)
            primary_panel = SimpleNamespace(
                set_connected=Mock(), set_status=Mock(), config=lambda: SerialConfig("COM9"),
                port_combo=SimpleNamespace(currentData=lambda: "COM9"))
            secondary_panel = SimpleNamespace(
                set_connected=Mock(), set_status=Mock(), config=lambda: SerialConfig(""),
                port_combo=SimpleNamespace(currentData=lambda: ""))
            terminal = SimpleNamespace(
                send_target_combo=SourceCombo(), discard_pending_for_port=Mock(return_value=False))
            terminal_emulator = SimpleNamespace(
                input_source_combo=SourceCombo(), discard_pending=Mock())
            oscilloscope = SimpleNamespace(
                input_source_combo=SourceCombo(), discard_pending=Mock())
            window = SimpleNamespace(
                serial=primary_manager, serial_secondary=secondary_manager,
                serial_managers=[primary_manager, secondary_manager],
                serial_panel=primary_panel, serial_panel_secondary=secondary_panel,
                serial_panels=[primary_panel, secondary_panel],
                _serial_for=lambda slot=0: (primary_manager, secondary_manager)[slot],
                _panel_for=lambda slot=0: (primary_panel, secondary_panel)[slot],
                settings=SimpleNamespace(log_enabled=True, serial=None, serial_secondary=None),
                terminal=terminal, terminal_emulator=terminal_emulator, oscilloscope=oscilloscope,
                _receive_batcher=SimpleNamespace(drain=lambda: []),
                _flush_pending_messages=Mock(), _ports_changed=Mock(), _refresh_connection_ui=Mock(),
                _opening_ports=[None, None],
                _reconnect_delays=[None, None],
                _active_listener_slots=lambda: (0, 1),
                logger=logger,
                config_manager=SimpleNamespace(config_dir=Path(directory)),
                status_connection=Mock(),
                translator=Translator("en"),
                _error=Mock(), _system=Mock(),
            )
            MainWindow._connected(window, "COM9")
            path = logger.start.call_args.args[0]
            self.assertEqual(path.suffix, ".txt")
            self.assertEqual(len(logger.start.call_args.args), 1)
            self.assertEqual(terminal_emulator.input_source_combo.currentData(), 0)
            self.assertEqual(oscilloscope.input_source_combo.currentData(), 0)

    def test_close_event_flushes_pending_batch_and_uses_bounded_shutdown(self):
        event = SimpleNamespace(accept=Mock())
        sequence = []
        logger = Mock()
        logger.shutdown.side_effect = lambda **_kwargs: sequence.append("logger") or True
        window = SimpleNamespace(
            config_manager=SimpleNamespace(save=Mock()),
            _collect_settings=Mock(return_value=object()),
            _flush_pending_messages=Mock(side_effect=lambda: sequence.append("flush")),
            logger=logger,
            serial=SimpleNamespace(shutdown=Mock(side_effect=lambda: sequence.append("serial") or True)),
        )
        MainWindow.closeEvent(window, event)
        window._flush_pending_messages.assert_called_once_with()
        logger.shutdown.assert_called_once_with(timeout_ms=2000)
        window.serial.shutdown.assert_called_once_with()
        self.assertEqual(sequence, ["serial", "flush", "logger"])
        event.accept.assert_called_once_with()

    def test_close_event_warns_when_logger_shutdown_times_out(self):
        event = SimpleNamespace(accept=Mock())
        logger = Mock()
        logger.shutdown.return_value = False
        logger.last_error_detail = "writer still busy"
        window = SimpleNamespace(
            config_manager=SimpleNamespace(save=Mock()),
            _collect_settings=Mock(return_value=object()),
            _flush_pending_messages=Mock(),
            logger=logger,
            serial=SimpleNamespace(shutdown=Mock()),
            translator=Translator("zh_CN"),
        )
        with patch("embedded_serial_studio.ui.main_window.QMessageBox.warning") as warning:
            MainWindow.closeEvent(window, event)
        warning.assert_called_once()
        self.assertIn("writer still busy", warning.call_args.args[2])
        event.accept.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
