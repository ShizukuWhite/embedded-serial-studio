import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from embedded_serial_studio.ui.toolbox import Toolbox


class ResultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tool = Toolbox()
        self.addCleanup(self.tool.deleteLater)
        self.cards = self.tool.output.cards

    def test_formats_follow_byte_width(self):
        self.assertEqual(self.cards['float32'].field.text(), '1.0')
        self.tool.input.setPlainText('00 00 00 00 00 00 F0 3F')
        self.assertTrue(self.cards['float32'].isHidden())
        self.assertEqual(self.cards['float64'].field.text(), '1.0')
        self.tool.order.setCurrentIndex(1)
        self.assertNotEqual(self.cards['float64'].field.text(), '1.0')

    def test_copy_individual_values(self):
        with patch('embedded_serial_studio.ui.results_panel.QApplication') as app:
            for key, card in self.cards.items():
                if key in self.tool.values:
                    card.button.click()
                    app.clipboard().setText.assert_called_with(self.tool.values[key])
                    self.assertTrue(card.button.feedback.isActive())

    def test_long_data_and_return_to_word(self):
        self.tool.input.setPlainText('AD ' * 4000)
        bits = self.cards['Bits']
        self.assertEqual(bits.detail.toPlainText(), ' '.join(['10101101'] * 4000))
        self.tool.input.setPlainText('FF')
        self.assertTrue(bits.detail.isHidden())
        self.assertEqual(bits.field.text(), '11111111')

    def test_invalid_and_empty_clear_all_cards(self):
        for text in ['Z', '']:
            self.tool.input.setPlainText(text)
            self.assertTrue(all(c.isHidden() and not c.value for c in self.cards.values()))
            self.assertEqual(bool(self.tool.output.message.text()), bool(text))
