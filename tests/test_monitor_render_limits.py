import unittest
from datetime import datetime

from PySide6.QtWidgets import QApplication

from embedded_serial_studio.models import MessageDirection, SerialMessage
from embedded_serial_studio.ui.terminal_widget import TerminalWidget


class MonitorRenderLimitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.widget = TerminalWidget()
        self.widget.auto_scroll_check.setChecked(False)
        self.widget.timestamp_check.setChecked(False)
        self.addCleanup(self.widget.close)

    @staticmethod
    def _message(index, text=None):
        value = text if text is not None else f"line-{index}"
        return SerialMessage(
            datetime.now(), MessageDirection.RX, value.encode("utf-8"), "COM9", value,
        )

    def _flush_all(self):
        while self.widget._queue or self.widget._render_queue:
            self.widget.flush()
        self.app.processEvents()

    def test_each_monitor_message_is_a_real_bounded_document_block(self):
        self.widget.output.document().setMaximumBlockCount(5)
        self.widget.enqueue_many([self._message(index, f"line-{index}\n") for index in range(20)])

        self._flush_all()

        self.assertLessEqual(self.widget.output.document().blockCount(), 5)
        self.assertIn("line-19", self.widget.output.toPlainText())
        self.assertNotIn("line-0", self.widget.output.toPlainText())

    def test_character_limit_trims_old_history_but_keeps_newest_output(self):
        self.widget._max_history_chars = 96
        self.widget.enqueue_many([
            self._message(index, f"record-{index}-" + "x" * 16)
            for index in range(10)
        ])

        self._flush_all()

        output = self.widget.output.toPlainText()
        self.assertLessEqual(len(output), 96)
        self.assertIn("record-9", output)
        self.assertNotIn("record-0", output)

    def test_one_flush_respects_message_budget_and_leaves_backlog_queued(self):
        self.widget._max_frame_messages = 2
        self.widget.enqueue_many([self._message(index) for index in range(5)])

        self.widget.flush()

        self.assertEqual(len(self.widget._queue), 3)
        output = self.widget.output.toPlainText()
        self.assertIn("line-0", output)
        self.assertIn("line-1", output)
        self.assertNotIn("line-2", output)

    def test_pending_display_queue_is_bounded_and_counts_dropped_old_records(self):
        self.widget._max_queue_bytes = 250

        self.widget.enqueue_many([self._message(index, "x" * 20) for index in range(5)])

        self.assertLessEqual(self.widget._queued_bytes, 250)
        self.assertEqual(len(self.widget._queue), 2)
        self.assertEqual(self.widget._dropped_display_messages, 3)

    def test_inactive_monitor_keeps_bounded_backlog_without_rendering(self):
        self.widget.set_display_active(False)
        self.widget.enqueue_many([self._message(index) for index in range(3)])

        self.widget.flush()

        self.assertEqual(self.widget.output.toPlainText(), "")
        self.assertEqual(len(self.widget._queue), 3)
        self.widget.set_display_active(True)
        self.widget.flush()
        self.assertIn("line-2", self.widget.output.toPlainText())

    def test_oversized_single_read_is_rendered_in_bounded_display_chunks(self):
        payload = "x" * 10_000
        self.widget._max_frame_time_ms = 1000
        self.widget.enqueue(self._message(1, payload))

        self.widget.flush()

        rendered = self.widget.output.toPlainText()
        self.assertEqual(rendered.count("x"), len(payload))
        self.assertGreater(self.widget.output.document().blockCount(), 1)

    def test_large_filtered_record_is_matched_before_incremental_rendering(self):
        payload = "x" * 20_000 + "CROSSBOUNDARY" + "y" * 20_000
        self.widget.filter_edit.setText("CROSSBOUNDARY")
        self.widget.MAX_RENDER_CHARS_PER_FRAME = 512
        self.widget.enqueue(self._message(1, payload))

        self.widget.flush()

        self.assertGreater(self.widget._render_queue_chars, 0)
        self._flush_all()
        rendered = self.widget.output.toPlainText()
        self.assertIn("CROSSBOUNDARY", rendered)
        self.assertEqual(rendered.count("x"), 20_000)
        self.assertEqual(rendered.count("y"), 20_000)
        block_lengths = []
        block = self.widget.output.document().begin()
        while block.isValid():
            block_lengths.append(len(block.text()))
            block = block.next()
        self.assertLessEqual(
            max(block_lengths),
            self.widget.MAX_RENDER_BLOCK_CHARS,
        )

    def test_render_work_is_yielded_between_bounded_output_slices(self):
        self.widget.MAX_RENDER_CHARS_PER_FRAME = 128
        self.widget.MAX_RENDER_INSERT_CHARS = 64
        self.widget.enqueue(self._message(1, "z" * 1_000))

        self.widget.flush()

        self.assertLess(len(self.widget.output.toPlainText()), 1_000)
        self.assertGreater(self.widget._render_queue_chars, 0)
        self._flush_all()
        self.assertEqual(self.widget.output.toPlainText().count("z"), 1_000)


if __name__ == "__main__":
    unittest.main()
