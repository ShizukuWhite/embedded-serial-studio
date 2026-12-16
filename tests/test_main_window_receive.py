import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import datetime
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

from PySide6.QtWidgets import QApplication

from embedded_serial_studio.models import Counters, MessageDirection, SerialMessage
from embedded_serial_studio.ui.capture import RecentTraffic
from embedded_serial_studio.ui.main_window import MainWindow
from embedded_serial_studio.ui.receive_batcher import ReceiveBatcher
from embedded_serial_studio.ui.terminal_widget import TerminalWidget
from embedded_serial_studio.serial_comm.serial_config import SerialConfig


class TextControl:
    def __init__(self, text):
        self.text = text

    def currentText(self):
        return self.text


class SourceChoice:
    def __init__(self, slot=0):
        self.slot = slot

    def currentData(self):
        return self.slot

    def findData(self, slot):
        return slot

    def setCurrentIndex(self, slot):
        self.slot = slot


class ReceiveHarness:
    _received = MainWindow._received
    _transmitted = MainWindow._transmitted
    _disconnected = MainWindow._disconnected

    def __init__(self, max_batch_bytes=65_536):
        self.counters = Counters()
        self.port_counters = [Counters(), Counters()]
        self.serial = SimpleNamespace(port="COM9", is_connected=False, scan_ports=Mock(return_value=[]), write=Mock())
        self.serial_secondary = SimpleNamespace(port="COM10", is_connected=False, write=Mock())
        self.serial_managers = [self.serial, self.serial_secondary]
        self.terminal = SimpleNamespace(
            rx_encoding=TextControl("UTF-8"), tx_encoding=TextControl("UTF-8"),
            error_policy=TextControl("replace"), enqueue=Mock(), enqueue_many=Mock(),
            discard_pending=Mock(), discard_pending_for_port=Mock(return_value=False),
            send_target_combo=SourceChoice(), stop_timed_send=Mock())
        self.terminal_emulator = SimpleNamespace(
            enqueue_text=Mock(), discard_pending=Mock(),
            input_source_combo=SourceChoice())
        self.oscilloscope = SimpleNamespace(
            enqueue_data=Mock(), discard_pending=Mock(),
            input_source_combo=SourceChoice())
        self.response_engine = SimpleNamespace(enabled=True, record_sent=Mock())
        self.settings = SimpleNamespace(rx_encoding="UTF-8", tx_encoding="UTF-8",
                                        serial=SerialConfig("COM9"), serial_secondary=SerialConfig("COM10"))
        self.logger = SimpleNamespace(
            write=Mock(return_value=True), stop=Mock(), rejected_counts=(0, 0),
            last_error_detail="")
        self.recent = RecentTraffic()
        self._receive_batcher = ReceiveBatcher(max_batch_bytes)
        self._update_counters = Mock()
        self._update_log_failure_status = Mock()
        self._evaluate_auto_response = Mock()
        self._report_receive_batch_error = Mock()
        self._system = Mock()
        self._ports_changed = Mock()
        self._refresh_connection_ui = Mock()
        self._opening_ports = [None, None]
        self._reconnect_delays = [None, None]
        self._decode_warning_keys = set()
        self.decode_status = SimpleNamespace(
            showMessage=Mock(), currentMessage=Mock(return_value=""), clearMessage=Mock())
        self.statusBar = Mock(return_value=self.decode_status)
        def make_panel(port):
            return SimpleNamespace(
                set_connected=Mock(), set_status=Mock(),
                port_combo=SimpleNamespace(currentData=lambda: port),
                config=lambda: SerialConfig(port),
            )
        self.serial_panel, self.serial_panel_secondary = make_panel("COM9"), make_panel("COM10")
        self.serial_panels = [self.serial_panel, self.serial_panel_secondary]
        self.status_connection = SimpleNamespace(setText=Mock())
        self.translator = SimpleNamespace(text=lambda key, **values: key.format(**values))

    def __getattr__(self, name):
        if name in {"_decode_rx_at_arrival", "_decode_tx_at_arrival",
                    "_decode_with_raw_fallback", "_flush_pending_messages",
                    "_flush_pending_before_monitor_clear",
                    "_clear_display_backlog_status", "_serial_for", "_panel_for",
                    "_port_for_slot", "_messages_for_view_source", "_active_listener_slots", "_send_raw",
                    "_send_response_payload"} and hasattr(MainWindow, name):
            return getattr(MainWindow, name).__get__(self, type(self))
        raise AttributeError(name)


class MainWindowReceiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_received_evaluates_each_original_block_before_batch_flush(self):
        window = ReceiveHarness(max_batch_bytes=1024)
        window._received(b"A")
        window._received(b"B")

        self.assertEqual(window._evaluate_auto_response.call_args_list, [
            call(b"A", "A"), call(b"B", "B")
        ])
        self.assertEqual(window.terminal.enqueue_many.call_count, 0)
        window.terminal.enqueue.assert_not_called()
        window.oscilloscope.enqueue_data.assert_not_called()
        window._update_counters.assert_not_called()
        self.assertEqual((window.counters.rx_bytes, window.counters.rx_packets), (2, 2))

    def test_empty_read_is_ignored(self):
        window = ReceiveHarness()
        window._received(b"")
        self.assertEqual((window.counters.rx_bytes, window.counters.rx_packets), (0, 0))
        window._evaluate_auto_response.assert_not_called()
        self.assertEqual(window._receive_batcher.pending_bytes, 0)

    def test_receive_text_is_decoded_at_arrival_not_when_drained(self):
        window = ReceiveHarness()
        window._received("你好".encode("utf-8"))
        window.terminal.rx_encoding.text = "ASCII"
        window._flush_pending_messages()
        messages = window.terminal.enqueue_many.call_args.args[0]
        self.assertEqual(messages[0].decoded_text, "你好")

    def test_strict_decode_failure_preserves_and_routes_raw_rx_and_tx(self):
        window = ReceiveHarness(max_batch_bytes=1024)
        window.terminal.rx_encoding.text = "ASCII"
        window.terminal.tx_encoding.text = "ASCII"
        window.terminal.error_policy.text = "strict"

        window._received(b"\xff")
        window._transmitted(b"\xfe")
        window._flush_pending_messages()

        messages = window.terminal.enqueue_many.call_args.args[0]
        self.assertEqual([message.raw_data for message in messages], [b"\xff", b"\xfe"])
        self.assertEqual([message.decoded_text for message in messages], ["\ufffd", "\ufffd"])
        self.assertEqual([call.args[0].raw_data for call in window.logger.write.call_args_list],
                         [b"\xff", b"\xfe"])
        window._evaluate_auto_response.assert_called_once_with(b"\xff", "\ufffd")
        self.assertEqual(window.decode_status.showMessage.call_count, 2)

    def test_interleaved_rx_tx_records_keep_fifo_order(self):
        window = ReceiveHarness()
        window._received(b"R")
        window._transmitted(b"T")
        window._flush_pending_messages()
        messages = window.terminal.enqueue_many.call_args.args[0]
        self.assertEqual([item.direction for item in messages],
                         [MessageDirection.RX, MessageDirection.TX])
        self.assertEqual([item.raw_data for item in messages], [b"R", b"T"])
        self.assertEqual([item.args[0].raw_data for item in window.logger.write.call_args_list],
                         [b"R", b"T"])

    def test_plot_data_is_queued_without_skipping_logging(self):
        window = ReceiveHarness()
        window._received(b"A")
        window._flush_pending_messages()
        window.oscilloscope.enqueue_data.assert_called_once_with(b"A")
        window._report_receive_batch_error.assert_not_called()
        self.assertEqual(window.logger.write.call_args.args[0].raw_data, b"A")

    def test_two_port_receive_keeps_source_identity_in_the_shared_batch(self):
        window = ReceiveHarness()
        window._received(b"A", 0)
        window._received(b"B", 1)
        window._flush_pending_messages()

        messages = window.terminal.enqueue_many.call_args.args[0]
        self.assertEqual([(message.port, message.raw_data) for message in messages],
                         [("COM9", b"A"), ("COM10", b"B")])
        self.assertEqual((window.counters.rx_bytes, window.counters.rx_packets), (2, 2))
        self.assertEqual((window.port_counters[0].rx_bytes, window.port_counters[1].rx_bytes), (1, 1))
        self.assertEqual([entry.args[0].port for entry in window.logger.write.call_args_list],
                         ["COM9", "COM10"])

    def test_later_listener_keeps_its_identity_after_an_earlier_listener_is_removed(self):
        window = ReceiveHarness()
        window.serial_managers[1] = None
        window.serial_panels[1] = None
        window.serial_managers.append(SimpleNamespace(port="COM12", is_connected=True, write=Mock()))
        window.serial_panels.append(SimpleNamespace(port_combo=SimpleNamespace(currentData=lambda: "COM12")))
        window.port_counters.append(Counters())
        window._opening_ports.append(None)
        window._reconnect_delays.append(None)
        window._active_slots = [0, 2]
        window.oscilloscope.input_source_combo.slot = 2
        window.terminal_emulator.input_source_combo.slot = 2

        window._received(b"third", 2)
        window._flush_pending_messages()

        messages = window.terminal.enqueue_many.call_args.args[0]
        self.assertEqual([(message.port, message.raw_data) for message in messages], [("COM12", b"third")])
        window.oscilloscope.enqueue_data.assert_called_once_with(b"third")
        window.terminal_emulator.enqueue_text.assert_called_once_with("third")

    def test_scope_and_terminal_only_receive_their_selected_port(self):
        window = ReceiveHarness()
        window.oscilloscope.input_source_combo.slot = 1
        window.terminal_emulator.input_source_combo.slot = 1
        window._received(b"A", 0)
        window._received(b"B", 1)
        window._flush_pending_messages()

        window.oscilloscope.enqueue_data.assert_called_once_with(b"B")
        window.terminal_emulator.enqueue_text.assert_called_once_with("B")
        self.assertEqual([entry.args[0].port for entry in window.logger.write.call_args_list],
                         ["COM9", "COM10"])

    def test_selected_manual_send_and_auto_response_route_to_port_b(self):
        window = ReceiveHarness()
        window.serial_secondary.is_connected = True
        window.terminal.send_target_combo.slot = 1

        window._send_raw(b"manual")
        window._send_response_payload(b"automatic", 1)

        window.serial.write.assert_not_called()
        self.assertEqual(window.serial_secondary.write.call_args_list,
                         [call(b"manual"), call(b"automatic")])

    def test_logger_backpressure_refreshes_counts_without_duplicate_error_rows(self):
        window = ReceiveHarness()
        window.logger = SimpleNamespace(write=Mock(return_value=False), rejected_counts=(2, 7))
        window._received(b"A")
        window._received(b"BC")
        window._flush_pending_messages()
        self.assertEqual(window._update_log_failure_status.call_count, 2)
        window.terminal.enqueue.assert_not_called()

    def test_clear_discards_monitor_queue_without_replaying_batch_to_monitor(self):
        window = ReceiveHarness()
        terminal = TerminalWidget()
        self.addCleanup(terminal.close)
        window.terminal = terminal
        terminal.clear_requested.connect(window._flush_pending_before_monitor_clear)
        terminal.enqueue(SerialMessage(datetime.now(), MessageDirection.RX,
                                       b"old display", decoded_text="old display"))
        window._received(b"before clear")
        window.decode_status.currentMessage.return_value = "Monitor display backlog: dropped 1 records / 11 bytes"

        with patch.object(terminal, "enqueue_many", wraps=terminal.enqueue_many) as enqueue_many:
            terminal.clear()
        terminal.flush()

        self.assertEqual(terminal.output.toPlainText(), "")
        self.assertEqual(len(terminal._queue), 0)
        self.assertEqual(window.logger.write.call_args.args[0].raw_data, b"before clear")
        enqueue_many.assert_not_called()
        window.oscilloscope.enqueue_data.assert_called_once_with(b"before clear")
        window.terminal_emulator.enqueue_text.assert_called_once_with("before clear")
        window.decode_status.clearMessage.assert_called_once_with()

    def test_disconnect_flushes_pending_log_records_before_stop(self):
        window = ReceiveHarness()
        window._received(b"pending")
        window._disconnected("COM9")

        self.assertEqual(window.logger.write.call_args.args[0].raw_data, b"pending")
        window.logger.stop.assert_called_once()
        self.assertEqual(window.counters.rx_packets, 1)
        window.terminal.discard_pending_for_port.assert_called_once_with("COM9")
        window.terminal_emulator.discard_pending.assert_called_once_with()
        window.oscilloscope.discard_pending.assert_called_once_with()

    def test_disconnecting_one_port_does_not_stop_logging_for_the_other(self):
        window = ReceiveHarness()
        window.serial_secondary.is_connected = True
        window._disconnected("COM9")

        window.logger.stop.assert_not_called()
        window.serial_panel.set_connected.assert_called_once_with(False)
        self.assertEqual(window.terminal_emulator.input_source_combo.currentData(), 0)
        self.assertEqual(window.oscilloscope.input_source_combo.currentData(), 0)

    def test_receive_from_reset_port_is_visible_after_it_reconnects_beside_port_b(self):
        window = ReceiveHarness()
        window.serial_secondary.is_connected = True
        window._disconnected("COM9")
        window.serial.is_connected = True

        window._received(b"after reset", 0)
        window._flush_pending_messages()

        window.oscilloscope.enqueue_data.assert_called_once_with(b"after reset")
        window.terminal_emulator.enqueue_text.assert_called_once_with("after reset")

    def test_clear_counters_stays_zero_after_pending_batch_flush(self):
        window = ReceiveHarness()
        window._received(b"pending")
        window.counters.clear()
        window._flush_pending_messages()

        self.assertEqual((window.counters.rx_bytes, window.counters.rx_packets), (0, 0))
        window._update_counters.assert_called_once()


class ReceiveReplayTests(unittest.TestCase):
    def test_replay_accounting_is_exact_for_mixed_chunk_sizes(self):
        from scripts.benchmark_receive_batching import replay_chunks

        chunks = [b"\x00", b"\xff\x00", bytes(range(256))]
        result = replay_chunks(chunks, max_batch_bytes=512)

        self.assertEqual(result.input_bytes, sum(map(len, chunks)))
        self.assertEqual(result.input_blocks, len(chunks))
        self.assertEqual(result.output_bytes, result.input_bytes)
        self.assertEqual(result.output_blocks, result.input_blocks)
        self.assertEqual(result.raw_data, b"".join(chunks))
        self.assertGreaterEqual(result.batch_count, 1)
        self.assertGreaterEqual(result.max_pending_bytes, max(map(len, chunks)))


if __name__ == "__main__":
    unittest.main()
