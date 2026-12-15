import unittest
from unittest.mock import patch

from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QAbstractSlider, QApplication

from embedded_serial_studio.ui.terminal_emulator_widget import TerminalEmulatorWidget


class TerminalEmulatorScrollTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app = QApplication.instance() or QApplication([])

    def test_terminal_smart_auto_scroll(self):
        widget = TerminalEmulatorWidget(); widget.resize(500, 300); widget.show()
        widget.feed("".join(f"line {index}\n" for index in range(400))); self.app.processEvents()
        scrollbar = widget.screen.verticalScrollBar()
        self.assertEqual(scrollbar.value(), scrollbar.maximum())
        scrollbar.triggerAction(QAbstractSlider.SliderPageStepSub); self.app.processEvents()
        self.assertFalse(widget.auto_scroll_check.isChecked())
        widget.feed("latest\n"); self.app.processEvents()
        self.assertLess(scrollbar.value(), scrollbar.maximum())
        scrollbar.triggerAction(QAbstractSlider.SliderToMaximum); self.app.processEvents()
        self.assertTrue(widget.auto_scroll_check.isChecked())
        self.assertEqual(scrollbar.value(), scrollbar.maximum())
        widget.close()

    def test_user_text_cursor_does_not_change_output_position(self):
        widget = TerminalEmulatorWidget(); widget.auto_scroll_check.setChecked(False)
        widget.feed("first\n")
        visible_cursor = widget.screen.textCursor(); visible_cursor.movePosition(QTextCursor.Start)
        widget.screen.setTextCursor(visible_cursor)
        widget.feed("second\n")
        self.assertEqual(widget.screen.toPlainText(), "first\nsecond\n")

    def test_follow_does_not_steal_a_user_text_selection(self):
        widget = TerminalEmulatorWidget(); widget.resize(500, 300); widget.show()
        widget.feed("first\nsecond\n")
        cursor = widget.screen.textCursor(); cursor.movePosition(QTextCursor.Start)
        cursor.movePosition(QTextCursor.NextCharacter, QTextCursor.KeepAnchor, 5)
        widget.screen.setTextCursor(cursor)

        widget._scroll_follower.follow()
        self.app.processEvents()

        self.assertEqual(widget.screen.textCursor().selectedText(), "first")
        widget.close()

    def test_terminal_feed_schedules_only_one_follow_for_many_ansi_tokens(self):
        widget = TerminalEmulatorWidget()
        with patch.object(widget._scroll_follower, "follow", wraps=widget._scroll_follower.follow) as follow:
            widget.feed("a\x1b[31mb\x1b[0mc")

        self.assertEqual(follow.call_count, 1)
        self.assertEqual(widget.screen.toPlainText(), "abc")
        widget.close()

    def test_hidden_terminal_buffers_text_until_activated(self):
        widget = TerminalEmulatorWidget()
        widget.set_display_active(False)

        widget.enqueue_text("hello\n")
        self.app.processEvents()

        self.assertEqual(widget.screen.toPlainText(), "")
        self.assertEqual(widget._pending_chars, 6)
        widget.set_display_active(True)
        self.app.processEvents()
        self.assertEqual(widget.screen.toPlainText(), "hello\n")
        widget.close()

    def test_terminal_pending_text_is_bounded_and_resynchronizes_after_overflow(self):
        widget = TerminalEmulatorWidget()
        widget.set_display_active(False)
        widget._max_pending_chars = 10
        dropped = []
        widget.display_overflow.connect(dropped.append)

        widget.enqueue_text("abcdefgh")
        widget.enqueue_text("ijklmnop")
        widget.set_display_active(True)
        self.app.processEvents()

        self.assertEqual(dropped, [6])
        self.assertEqual(widget._pending_chars, 0)
        self.assertEqual(widget.screen.toPlainText(), "ghijklmnop")
        widget.close()

    def test_terminal_document_trims_old_history_by_character_limit(self):
        widget = TerminalEmulatorWidget()
        widget.screen._max_history_chars = 64
        widget.feed("".join(f"line-{index:02d} abcdefgh\n" for index in range(20)))

        self.assertLessEqual(len(widget.screen.toPlainText()), 64)
        self.assertIn("line-19", widget.screen.toPlainText())
        self.assertNotIn("line-00", widget.screen.toPlainText())
        widget.close()

    def test_long_unbroken_stream_is_drained_in_bounded_slices_and_keeps_tail(self):
        widget = TerminalEmulatorWidget()
        widget.set_display_active(False)
        widget._max_chars_per_frame = 2_048
        widget._max_chars_per_slice = 256
        widget._max_frame_time_ms = 1_000
        text = "x" * 20_000 + "LATEST"
        widget.enqueue_text(text)
        widget.set_display_active(True)
        widget._render_timer.stop()

        drain_count = 0
        while widget._pending_text:
            before = widget._pending_chars
            widget._drain_pending_text()
            consumed = before - widget._pending_chars
            self.assertGreater(consumed, 0)
            self.assertLessEqual(consumed, widget._max_chars_per_frame)
            self.assertLessEqual(len(widget._output_cursor.block().text()), widget.screen.MAX_LINE_CHARS)
            drain_count += 1
            widget._render_timer.stop()
            self.app.processEvents()

        self.assertGreater(drain_count, 1)
        self.assertEqual(len(widget.screen.toPlainText()), widget.screen.MAX_LINE_CHARS)
        self.assertTrue(widget.screen.toPlainText().endswith("LATEST"))
        widget.close()

    def test_ansi_control_sequence_survives_render_slice_boundaries(self):
        widget = TerminalEmulatorWidget()
        widget.set_display_active(False)
        widget._max_chars_per_frame = 4
        widget._max_chars_per_slice = 2
        widget._max_frame_time_ms = 1_000
        widget.enqueue_text("a\x1b[31mred\x1b[0mz")
        widget.set_display_active(True)
        widget._render_timer.stop()

        while widget._pending_text:
            widget._drain_pending_text()
            widget._render_timer.stop()
            self.app.processEvents()

        self.assertEqual(widget.screen.toPlainText(), "aredz")
        red = widget.screen.document().find("red")
        self.assertEqual(red.charFormat().foreground().color().name(), "#ed8796")
        widget.close()

    def test_carriage_return_trimming_preserves_new_text_at_line_start(self):
        widget = TerminalEmulatorWidget()
        widget.screen.MAX_LINE_CHARS = 8
        trimmed = []
        widget.history_trimmed.connect(trimmed.append)
        widget.feed("abcdefghij")
        self.assertEqual(widget.screen.toPlainText(), "cdefghij")

        widget._trim_notice_timer.stop()
        widget._emit_history_trim_notice()
        self.assertEqual(trimmed, [2])

        widget.feed("\rXYZ")

        self.assertEqual(widget.screen.toPlainText(), "XYZfghij")
        self.assertEqual(len(widget.screen.toPlainText()), 8)
        widget.close()

    def test_cursor_up_then_carriage_return_updates_only_the_active_line(self):
        widget = TerminalEmulatorWidget()
        widget.feed("one\ntwo\n")

        widget.feed("\x1b[1A\rT")

        self.assertEqual(widget.screen.toPlainText(), "one\nTwo\n")
        widget.close()

    def test_large_completed_line_is_bounded_before_newline(self):
        widget = TerminalEmulatorWidget()
        widget.screen.MAX_LINE_CHARS = 32

        widget.feed("discard-" + "x" * 128 + "\nlatest\n")

        blocks = []
        block = widget.screen.document().begin()
        while block.isValid():
            blocks.append(block.text())
            block = block.next()
        self.assertTrue(blocks[0].endswith("x" * 32))
        self.assertTrue(all(len(line) <= 32 for line in blocks))
        self.assertIn("latest", widget.screen.toPlainText())
        widget.close()

    def test_plain_mode_also_bounds_completed_lines_and_handles_carriage_return(self):
        widget = TerminalEmulatorWidget()
        widget.screen.MAX_LINE_CHARS = 32
        widget.ansi_check.setChecked(False)

        widget.feed("discard-" + "x" * 128 + "\r\nlatest\r\n")

        blocks = []
        block = widget.screen.document().begin()
        while block.isValid():
            blocks.append(block.text())
            block = block.next()
        self.assertTrue(blocks[0].endswith("x" * 32))
        self.assertEqual(blocks[1], "latest")
        self.assertTrue(all(len(line) <= 32 for line in blocks))
        widget.clear()
        widget.feed("abcdefgh\rXY")
        self.assertEqual(widget.screen.toPlainText(), "XYcdefgh")
        widget.close()

    def test_unicode_terminal_cursor_keeps_codepoints_and_qt_offsets_aligned(self):
        widget = TerminalEmulatorWidget()
        widget.feed("\x1b[31mA😀B\x1b[0m")

        emoji = widget.screen.document().find("😀")
        self.assertFalse(emoji.isNull())
        self.assertEqual(emoji.charFormat().foreground().color().name(), "#ed8796")

        widget.feed("\rZ")

        self.assertEqual(widget.screen.toPlainText(), "Z😀B")
        widget.close()


if __name__ == "__main__": unittest.main()
