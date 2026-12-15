import unittest

from PySide6.QtWidgets import QApplication

from embedded_serial_studio.ui.oscilloscope_widget import OscilloscopeWidget


class OscilloscopeVisibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_refresh_timer_runs_only_while_view_is_active(self):
        widget = OscilloscopeWidget(capacity=32)
        self.addCleanup(widget.close)

        self.assertFalse(widget._timer.isActive())
        widget.set_view_active(True)
        self.assertTrue(widget._timer.isActive())
        widget.set_view_active(False)
        self.assertFalse(widget._timer.isActive())

    def test_advanced_controls_start_collapsed_and_can_be_opened(self):
        widget = OscilloscopeWidget(capacity=32)
        self.addCleanup(widget.close)
        self.assertTrue(widget.advanced_panel.isHidden())
        widget.advanced_toggle.setChecked(True)
        self.assertFalse(widget.advanced_panel.isHidden())
        widget.advanced_toggle.setChecked(False)
        self.assertTrue(widget.advanced_panel.isHidden())

    def test_empty_state_shows_example_for_selected_format(self):
        widget = OscilloscopeWidget(capacity=32)
        self.addCleanup(widget.close)
        widget._update_status()
        self.assertIn("12.3", widget.empty_label.text())
        self.assertIs(widget.empty_label.parentWidget().layout().currentWidget(), widget.empty_label)
        widget.parser_combo.setCurrentIndex(widget.parser_combo.findData("Digital 0/1"))
        self.assertIn("00 01 01 00", widget.empty_label.text())

    def test_digital_parser_ingests_samples_as_one_channel_batch(self):
        widget = OscilloscopeWidget(capacity=16)
        self.addCleanup(widget.close)
        widget.parser_combo.setCurrentText("Digital 0/1")

        count = widget.feed(b"\x00\x01x10")
        indices, values = widget.buffer.snapshot()["D0"]

        self.assertEqual(count, 4)
        self.assertEqual(widget.buffer.sample_index, 4)
        self.assertEqual(indices.tolist(), [0, 1, 2, 3])
        self.assertEqual(values.tolist(), [0.0, 1.0, 1.0, 0.0])

    def test_queued_ascii_data_is_processed_in_bounded_slices(self):
        widget = OscilloscopeWidget(capacity=128)
        self.addCleanup(widget.close)
        widget._max_parse_bytes_per_frame = 16
        payload = b"1.25\n" * 30

        widget.enqueue_data(payload)
        widget._parse_timer.stop()
        self.assertEqual(widget._pending_bytes, len(payload))
        self.assertEqual(widget.buffer.sample_index, 0)

        drain_calls = 0
        while widget._pending_data:
            widget._parse_timer.stop()
            widget._drain_pending_data()
            drain_calls += 1

        self.assertGreater(drain_calls, 1)
        self.assertEqual(widget._pending_bytes, 0)
        self.assertEqual(widget._bytes_seen, len(payload))
        self.assertEqual(widget.buffer.sample_index, 30)
        self.assertEqual(widget.buffer.stats("CH1")[0], 1.25)

    def test_plot_queue_overflow_drops_old_pending_bytes_and_resets_parser(self):
        widget = OscilloscopeWidget(capacity=32)
        self.addCleanup(widget.close)
        widget._max_pending_bytes = 32
        dropped = []
        widget.plot_data_overflow.connect(dropped.append)

        widget.enqueue_data(b"1.0\n" * 8)
        widget.enqueue_data(b"2.0\n" * 8)
        widget._parse_timer.stop()
        while widget._pending_data:
            widget._parse_timer.stop()
            widget._drain_pending_data()

        self.assertEqual(dropped, [32])
        self.assertEqual(widget._bytes_seen, 64)
        self.assertEqual(widget.buffer.sample_index, 8)
        self.assertEqual(widget.buffer.stats("CH1")[0], 2.0)


if __name__ == "__main__":
    unittest.main()
