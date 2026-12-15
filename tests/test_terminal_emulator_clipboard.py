import unittest

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent, QTextCursor
from PySide6.QtWidgets import QApplication

from embedded_serial_studio.ui.terminal_emulator_widget import TerminalScreen


class TerminalEmulatorClipboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.screen = TerminalScreen()
        self.sent_payloads = []
        self.screen.key_bytes.connect(self.sent_payloads.append)

    def _press(self, key, modifiers, text=""):
        event = QKeyEvent(QKeyEvent.KeyPress, key, modifiers, text)
        QApplication.sendEvent(self.screen, event)
        self.app.processEvents()

    def test_ctrl_c_copies_selected_terminal_text_without_sending_etx(self):
        self.screen.setPlainText("copied terminal output")
        cursor = self.screen.textCursor()
        cursor.select(QTextCursor.Document)
        self.screen.setTextCursor(cursor)
        self.app.clipboard().clear()

        self._press(Qt.Key_C, Qt.ControlModifier, "c")

        self.assertEqual(self.app.clipboard().text(), "copied terminal output")
        self.assertEqual(self.sent_payloads, [])

    def test_ctrl_c_without_selection_still_sends_etx(self):
        self._press(Qt.Key_C, Qt.ControlModifier, "c")

        self.assertEqual(self.sent_payloads, [b"\x03"])

    def test_ctrl_shift_c_sends_etx_even_when_text_is_selected(self):
        self.screen.setPlainText("selected output")
        cursor = self.screen.textCursor()
        cursor.select(QTextCursor.Document)
        self.screen.setTextCursor(cursor)

        self._press(Qt.Key_C, Qt.ControlModifier | Qt.ShiftModifier, "c")

        self.assertEqual(self.sent_payloads, [b"\x03"])

    def test_ctrl_v_sends_clipboard_text_as_utf8(self):
        self.app.clipboard().setText("状态\r\n")

        self._press(Qt.Key_V, Qt.ControlModifier, "v")

        self.assertEqual(self.sent_payloads, ["状态\r\n".encode("utf-8")])


if __name__ == "__main__":
    unittest.main()
