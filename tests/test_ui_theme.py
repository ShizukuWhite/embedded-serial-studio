import unittest

from PySide6.QtWidgets import QApplication

from embedded_serial_studio.app.application import application_font, dark_style
from embedded_serial_studio.ui.auto_response_widget import AutoResponseWidget


class UiThemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app = QApplication.instance() or QApplication([])

    def test_font_stack_is_explicit_and_chinese_capable(self):
        families = application_font().families()
        self.assertEqual(families[0], "Microsoft YaHei UI")
        self.assertIn("Segoe UI", families)

    def test_packaged_icon_paths_are_resolved(self):
        style = dark_style()
        self.assertNotIn("__CHECK__", style)
        self.assertIn("check.svg", style)

    def test_auto_response_numbers_do_not_embed_text_suffixes(self):
        widget = AutoResponseWidget()
        self.assertEqual(widget.maximum_rate.suffix(), "")
        self.assertEqual(widget.loop_window.suffix(), "")


if __name__ == "__main__": unittest.main()
