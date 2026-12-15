import unittest
from datetime import datetime, timedelta

from PySide6.QtWidgets import QAbstractSlider, QApplication

from embedded_serial_studio.models import MessageDirection, SerialMessage
from embedded_serial_studio.ui.terminal_widget import TerminalWidget


class TerminalBinaryDisplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app = QApplication.instance() or QApplication([])

    def test_binary_text_is_escaped_instead_of_replacement_glyphs(self):
        message = SerialMessage(datetime.now(), MessageDirection.RX, b"\x00\xff", "COM9", "\x00�")
        self.assertEqual(TerminalWidget._safe_text(message), r"\x00\xFF")

    def test_regular_utf8_text_is_preserved(self):
        message = SerialMessage(datetime.now(), MessageDirection.RX, "你好".encode(), "COM9", "你好")
        self.assertEqual(TerminalWidget._safe_text(message), "你好")

    def test_monitor_identifies_the_source_port(self):
        widget = TerminalWidget()
        self.addCleanup(widget.close)
        widget.timestamp_check.setChecked(False)
        message = SerialMessage(datetime.now(), MessageDirection.RX, b"hello", "COM10", "hello")
        self.assertEqual(widget._format(message), "[COM10] RX hello")

    def test_adjacent_single_byte_chunks_are_coalesced(self):
        now = datetime.now()
        messages = [
            SerialMessage(now, MessageDirection.RX, b"\x00", "COM9", "\x00"),
            SerialMessage(now + timedelta(milliseconds=2), MessageDirection.RX, b"\xff", "COM9", "�"),
        ]
        result = TerminalWidget._coalesce(messages)
        self.assertEqual(len(result), 1); self.assertEqual(result[0].raw_data, b"\x00\xff")

    def test_coalescing_preserves_text_decoded_with_selected_encoding(self):
        now = datetime.now()
        messages = [
            SerialMessage(now, MessageDirection.RX, "\u4e2d".encode("gbk"), "COM9", "\u4e2d"),
            SerialMessage(now + timedelta(milliseconds=2), MessageDirection.RX,
                          "\u6587".encode("gbk"), "COM9", "\u6587"),
        ]

        result = TerminalWidget._coalesce(messages)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].decoded_text, "\u4e2d\u6587")
        self.assertEqual(TerminalWidget._safe_text(result[0]), "\u4e2d\u6587")

    def test_chunks_outside_window_remain_separate(self):
        now = datetime.now()
        messages = [SerialMessage(now, MessageDirection.RX, b"A"), SerialMessage(now + timedelta(milliseconds=100), MessageDirection.RX, b"B")]
        self.assertEqual(len(TerminalWidget._coalesce(messages)), 2)

    def test_adjacent_chunks_from_different_ports_never_coalesce(self):
        now = datetime.now()
        messages = [
            SerialMessage(now, MessageDirection.RX, b"A", "COM9", "A"),
            SerialMessage(now + timedelta(milliseconds=1), MessageDirection.RX, b"B", "COM10", "B"),
        ]
        result = TerminalWidget._coalesce(messages)
        self.assertEqual([(message.port, message.raw_data) for message in result],
                         [("COM9", b"A"), ("COM10", b"B")])

    def test_user_scroll_disables_follow_and_bottom_reenables_it(self):
        widget = TerminalWidget(); widget.resize(500, 300); widget.show()
        now = datetime.now()
        for index in range(300):
            widget.enqueue(SerialMessage(now, MessageDirection.RX, f"line {index}".encode(), "COM9", f"line {index}"))
        widget.flush(); self.app.processEvents(); widget.flush(); self.app.processEvents()
        scrollbar = widget.output.verticalScrollBar()
        self.assertGreater(scrollbar.maximum(), 0)
        scrollbar.triggerAction(QAbstractSlider.SliderPageStepSub); self.app.processEvents()
        self.assertFalse(widget.auto_scroll_check.isChecked())
        widget.enqueue(SerialMessage(now, MessageDirection.RX, b"latest", "COM9", "latest"))
        widget.flush(); self.app.processEvents()
        self.assertLess(scrollbar.value(), scrollbar.maximum())
        scrollbar.triggerAction(QAbstractSlider.SliderToMaximum); self.app.processEvents()
        self.assertTrue(widget.auto_scroll_check.isChecked())
        self.assertEqual(scrollbar.value(), scrollbar.maximum())
        widget.close()

    def test_enabling_auto_scroll_immediately_moves_to_bottom(self):
        widget = TerminalWidget(); widget.resize(500, 300); widget.show()
        widget.auto_scroll_check.setChecked(False)
        widget.output.setPlainText("\n".join(f"line {index}" for index in range(300)))
        self.app.processEvents(); scrollbar = widget.output.verticalScrollBar(); scrollbar.setValue(0)
        widget.auto_scroll_check.setChecked(True); self.app.processEvents()
        self.assertEqual(scrollbar.value(), scrollbar.maximum())
        widget.close()


if __name__ == "__main__": unittest.main()
