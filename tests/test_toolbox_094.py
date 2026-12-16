import os
import unittest
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QCheckBox
from embedded_serial_studio.ui.toolbox import Toolbox
from embedded_serial_studio.ui.word_panel import operate


class Words(unittest.TestCase):
    def test_shift(self):
        self.assertEqual(operate(0x81,8,'left'),2)
        self.assertEqual(operate(0x81,8,'right'),0x40)
        self.assertEqual(operate(0x81,8,'left',8),0)
        self.assertEqual(operate(0x81,8,'right',8),0)

    def test_rotate(self):
        for width in range(8,65,8):
            x=(1<<(width-1))+5
            for k in range(1,width+1):
                y=operate(x,width,'rol',k)
                self.assertEqual(operate(y,width,'ror',k),x)
            self.assertEqual(operate(x,width,'rol',1),11)

    def test_selection(self):
        self.assertEqual(operate(0xFFFF,16,'zero',span=(5,10)),0xF81F)
        self.assertEqual(operate(0,16,'ones',span=(1,7)),254)
        self.assertEqual(operate(0x0F,8,'flip'),0xF0)


class BitEditor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.t=Toolbox()
        self.t.resize(900,660)
        self.t.show()
        self.addCleanup(self.t.close)
        self.panel=self.t.register
        self.s=self.panel.strip
        self.app.processEvents()

    def point(self,i):
        return self.s.cell(i).center().toPoint()

    def test_drag(self):
        self.assertFalse(self.s.findChildren(QCheckBox))
        QTest.mousePress(self.s,Qt.LeftButton,pos=self.point(19))
        QTest.mouseMove(self.s,self.point(9))
        QTest.mouseRelease(self.s,Qt.LeftButton,pos=self.point(9))
        self.assertEqual(self.s.span,(9,19))
        self.assertEqual(self.s.value,0x3F800000)
        QTest.keyClick(self.s,Qt.Key_1)
        self.assertEqual(self.s.value,0x3F8FFE00)
        QTest.keyClick(self.s,Qt.Key_0)
        self.assertEqual(self.s.value,0x3F800000)

    def test_assign(self):
        self.s.select(15,8)
        for text in ('0x42','66'):
            self.panel.number.setText(text)
            self.panel.assign()
            self.assertEqual(self.t.input.toPlainText(),'00 42 80 3F')
            self.panel.apply('zero')
        self.panel.number.setText('256')
        self.panel.assign()
        self.assertEqual(self.s.value,0x3F800000)
        self.assertEqual(self.panel.mask,'0x0000FF00')

    def test_keyboard(self):
        self.s.select(0)
        QTest.keyClick(self.s,Qt.Key_Left,Qt.ShiftModifier)
        self.assertEqual(self.s.span,(0,1))
        QTest.keyClick(self.s,Qt.Key_Space)
        self.assertEqual(self.s.value,0x3F800003)
        QTest.keyClick(self.s,Qt.Key_Escape)
        self.assertEqual(self.s.span,(0,31))

    def test_endian(self):
        self.t.input.setPlainText('00 01')
        self.panel.apply('right')
        self.assertEqual(self.t.input.toPlainText(),'80 00')
        self.t.order.setCurrentIndex(1)
        self.panel.apply('right')
        self.assertEqual(self.t.input.toPlainText(),'40 00')

    def test_undo(self):
        self.t.mode.setCurrentText('float32')
        self.t.input.setPlainText('1.5')
        self.panel.apply('left')
        self.t.restore(self.t.history,self.t.future)
        self.assertEqual(self.t.mode.currentText(),'float32')
        self.assertEqual(self.t.input.toPlainText(),'1.5')
        self.t.restore(self.t.future,self.t.history)
        self.assertEqual(self.s.value,0x7F800000)

    def test_widths(self):
        for n in range(1,9):
            self.t.input.setPlainText('00 '*n)
            self.app.processEvents()
            for i in range(n*8):
                self.assertEqual(self.s.hit(self.point(i)),i)
            self.panel.apply('ones')
            self.assertEqual(self.s.value,(1<<(8*n))-1)
        self.t.input.setPlainText('00 '*9)
        self.assertTrue(self.panel.isHidden())
        self.assertIn('CRC16-MODBUS',self.t.values)
