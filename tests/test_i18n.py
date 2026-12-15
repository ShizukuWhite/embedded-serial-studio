import unittest

from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QPushButton, QTableWidget, QTableWidgetItem, QWidget

from embedded_serial_studio.i18n import Translator


class TranslatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app = QApplication.instance() or QApplication([])

    def test_catalog_and_format_values(self):
        translator = Translator("zh_CN")
        self.assertEqual(translator.text("Open Port"), "打开串口")
        self.assertEqual(translator.text("Reconnect in {seconds:g} s — {port}", seconds=2, port="COM7"), "将在 2 秒后重连 — COM7")
        decode_warning = translator.text(
            "Could not decode {direction} data as {encoding}; raw bytes were preserved.",
            direction="RX", encoding="ASCII")
        self.assertEqual(decode_warning, "\u65e0\u6cd5\u6309 ASCII \u89e3\u7801RX \u6570\u636e\uff1b\u539f\u59cb\u5b57\u8282\u5df2\u4fdd\u7559\u3002")

    def test_widget_translation_is_reversible(self):
        root = QWidget(); button = QPushButton("Clear", root); label = QLabel("Disconnected", root)
        table = QTableWidget(0, 1, root); table.setHorizontalHeaderItem(0, QTableWidgetItem("Name"))
        translator = Translator("zh_CN"); translator.apply(root)
        self.assertEqual(button.text(), "清空"); self.assertEqual(label.text(), "未连接"); self.assertEqual(table.horizontalHeaderItem(0).text(), "名称")
        translator.language = "en"; translator.apply(root)
        self.assertEqual(button.text(), "Clear"); self.assertEqual(label.text(), "Disconnected"); self.assertEqual(table.horizontalHeaderItem(0).text(), "Name")

    def test_unknown_language_falls_back_to_english(self):
        translator = Translator("unknown")
        self.assertEqual(translator.language, "en")

    def test_marked_combo_translates_labels_without_changing_item_data(self):
        combo = QComboBox()
        combo.addItem("Odd", "Odd")
        combo.addItem("RTS/CTS", "RTS/CTS")
        combo.setProperty("i18n_items", True)
        translator = Translator("zh_CN")
        translator.apply(combo)
        self.assertEqual(combo.itemText(0), "奇校验")
        self.assertEqual(combo.itemData(0), "Odd")
        self.assertEqual(combo.itemText(1), "RTS/CTS 硬件流控")
        translator.set_language("en")
        translator.apply(combo)
        self.assertEqual(combo.itemText(0), "Odd")
        self.assertEqual(combo.itemData(1), "RTS/CTS")


if __name__ == "__main__": unittest.main()
