import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock,patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtTest import QTest
from embedded_serial_studio.config import ConfigManager
from embedded_serial_studio.ui.main_window import MainWindow
from embedded_serial_studio.protocol.modbus import request,seal,decode,Matcher
from embedded_serial_studio.ui.toolbox import describe,unpack_input


class RegisterTests(unittest.TestCase):
    def test_reference(self):
        self.assertEqual(request(1,3,0,10).hex(),'01030000000ac5cd')

    def test_address_limits(self):
        for args in [(0,3,0,1),(248,3,0,1),(1,4,65535,2),(1,3,0,126),
                     (1,16,0,0,[1]*124),(1,6,0,0,[65536])]:
            with self.assertRaises(ValueError):
                request(*args)

    def test_writes(self):
        for fn,values in [(6,[12]),(16,[1,2,3])]:
            q=request(10,fn,300,0,values)
            self.assertEqual(decode(q)[1],list(enumerate(values,300)))
            response=seal(q[:6])
            self.assertEqual(Matcher(q).feed(response),response)

    def test_resync(self):
        m=Matcher(request(1,4,0,2))
        ok=seal(bytes.fromhex('01 04 04 01 01 02 02'))
        self.assertIsNone(m.feed(b'\xff'+ok[:-1]+bytes([ok[-1]^1])+ok[:3]))
        self.assertEqual(m.feed(ok[3:]),ok)
        self.assertGreater(m.errors,0)

    def test_exception(self):
        frame=seal(b'\x01\x83\x02')
        self.assertEqual(Matcher(request(1,3,0,2)).feed(frame),frame)
        self.assertEqual(decode(frame),('Exception',[(None,2)]))

    def test_crc(self):
        with self.assertRaises(ValueError):
            decode(bytes.fromhex('01 03 00 00 00 0A 00 00'))

    def test_tools(self):
        for order in ('little','big'):
            raw=unpack_input('float32','1.5',order)
            v=describe(raw,order)
            self.assertEqual(v['float32'],'1.5')
            for k in ('HEX','Bits','C array'):
                self.assertEqual(unpack_input(k,v[k],order),raw)
        self.assertEqual(describe(b'123456789','big')['CRC16-MODBUS'],'0x4B37')


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.w=MainWindow(ConfigManager(self.root))
        self.addCleanup(self.w.close)
        self.w.show()

    def test_replay_isolation(self):
        r=self.w.replay
        self.w.tabs.setCurrentWidget(r)
        path=self.root/'capture.jsonl'
        path.write_text('\n'.join(json.dumps(dict(timestamp='2026-01-01T00:00:00.000',
            raw_hex='AA5501000200',direction=d,port=p)) for p,d in
            [('COM1','RX'),('COM1','TX'),('COM2','RX')]))
        with patch.object(self.w,'_received') as received, patch.object(self.w,'_send_raw') as tx:
            r.load(path)
            r.pause()
            self.assertFalse(r.timer.isActive())
            r.play()
            r.tick()
            self.assertEqual(r.frames.total,1)
            self.assertEqual(r.count,3)
            self.assertEqual(self.w.counters.rx_bytes,0)
            received.assert_not_called()
            tx.assert_not_called()
            r.source.setCurrentIndex(1)
            r.rewind()
            r.play()
            r.tick()
            self.assertEqual(r.frames.total,1)
            self.assertEqual(r.source.currentText(),'COM2')

    def test_bad_log(self):
        path=self.root/'broken.jsonl'
        path.write_text('invalid')
        r=self.w.replay
        r.load(path)
        r.tick()
        self.assertFalse(r.timer.isActive())
        self.assertIsNone(r.stream)

    def test_simulation(self):
        r=self.w.rtu
        r.simulate()
        self.assertEqual(r.rows,[(0,100),(1,101)])
        self.assertEqual(r.ok,0)
        self.assertFalse(r.polling)

    def test_poll_cancel(self):
        r=self.w.rtu
        self.w.tabs.setCurrentWidget(r)
        r.source(9,'COM9')
        mgr=Mock(is_connected=True)
        with patch.object(self.w,'_serial_for',return_value=mgr):
            r.begin()
            mgr.write.assert_called_once()
            answer=seal(bytes.fromhex('01 03 04 00 01 00 02'))
            r.receive(8,answer)
            self.assertEqual(r.ok,0)
            r.receive(9,answer)
            self.assertEqual(r.ok,1)
            self.assertTrue(r.next.isActive())
            r.source(10,'COM10')
            self.assertFalse(r.next.isActive())
            r.begin()
            self.w.tabs.setCurrentIndex(0)
            self.assertFalse(r.polling)

    def test_write_cancel(self):
        r=self.w.rtu
        self.w.tabs.setCurrentWidget(r)
        r.source(9,'COM9')
        mgr=Mock(is_connected=True,port='COM9')
        with patch.object(self.w,'_serial_for',return_value=mgr),patch.object(
                QMessageBox,'question',return_value=QMessageBox.Cancel):
            r.fn.setCurrentIndex(2)
            r.send()
            mgr.write.assert_not_called()
            self.assertFalse(r.poll.isEnabled())

    def test_bit_editor(self):
        tool=self.w.toolbox
        from PySide6.QtCore import Qt
        self.w.tabs.setCurrentWidget(tool)
        strip=tool.register.strip
        QTest.mouseClick(strip,Qt.LeftButton,pos=strip.cell(0).center().toPoint())
        self.assertEqual(tool.input.toPlainText(),'01 00 80 3F')
