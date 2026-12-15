import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from embedded_serial_studio.app.application import dark_style
from embedded_serial_studio.sending import MultiSendCommand
from embedded_serial_studio.ui.multi_send_widget import MultiSendWidget


class MultiSendLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_widget(self):
        widget = MultiSendWidget()
        widget.setStyleSheet(dark_style())
        widget.resize(850, 600)
        widget.show()
        self.app.processEvents()
        self.addCleanup(widget.close)
        return widget

    def test_rows_fit_embedded_controls_without_overlapping(self):
        widget = self.make_widget()
        table = widget.table
        for column in (2, 3, 4, 5):
            first = table.cellWidget(0, column)
            second = table.cellWidget(1, column)
            self.assertGreaterEqual(table.rowHeight(0), first.sizeHint().height())
            self.assertLess(first.geometry().bottom(), second.geometry().top())
        self.assertGreaterEqual(table.columnWidth(3), table.cellWidget(0, 3).sizeHint().width())
        self.assertGreaterEqual(table.columnWidth(5), table.cellWidget(0, 5).sizeHint().width())

    def test_large_font_recomputes_row_height_and_narrow_window_scrolls(self):
        widget = self.make_widget()
        font = QFont(widget.font())
        font.setPointSize(20)
        widget.setFont(font)
        widget.resize(380, 400)
        self.app.processEvents()
        widget._update_row_height()
        for column in (2, 3, 4, 5):
            self.assertGreaterEqual(widget.table.rowHeight(0), widget.table.cellWidget(0, column).sizeHint().height())
        self.assertGreater(widget.table.horizontalScrollBar().maximum(), 0)

    def test_commands_and_send_button_still_work(self):
        widget = self.make_widget()
        command = MultiSendCommand(name="Test", content="AA 55", hex_mode=True, line_ending="LF", shortcut="F2")
        widget.set_commands([command])
        sent = []
        widget.send_requested.connect(lambda text, hex_mode, ending: sent.append((text, hex_mode, ending)))
        widget.table.cellWidget(0, 5).click()
        self.assertEqual(sent, [("AA 55", True, "LF")])
        self.assertEqual(widget.commands()[0], command)


if __name__ == "__main__":
    unittest.main()
