import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import Mock,patch
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from embedded_serial_studio.response.framing import Framer
from embedded_serial_studio.response import AutoResponseEngine,AutoResponseRule
from embedded_serial_studio.logging_service.volumes import Volumes
from embedded_serial_studio.protocol import BinaryFrameParser,BinaryProtocolConfig,BinaryField
from embedded_serial_studio.ui.frame_inspector import example,fields
from embedded_serial_studio.ui.main_window import MainWindow
from embedded_serial_studio.config import ConfigManager,AppSettings
from embedded_serial_studio.serial_comm.serial_worker import SerialWorker


class Streams(unittest.TestCase):
    def test_split_join(self):
        for key,eol in [('CR',b'\r'),('LF',b'\n'),('CRLF',b'\r\n')]:
            f=Framer(key)
            self.assertEqual(f.feed(b'A'),[])
            self.assertEqual(f.feed(b'T'+eol+b'AT'+eol),[b'AT'+eol]*2)

    def test_fixed(self):
        f=Framer('Fixed',3)
        self.assertEqual(f.feed(b'12345'),[b'123'])
        self.assertEqual(f.feed(b'6789'),[b'456',b'789'])

    def test_markers(self):
        f=Framer('Markers',head=b'AB',tail=b'CD')
        out=[]
        for x in b'junkAB1CDAB2CDzzz':
            out+=f.feed(bytes([x]))
        self.assertEqual(out,[b'AB1CD',b'AB2CD'])

    def test_oversize(self):
        f=Framer('LF')
        f.feed(b'x'*70000)
        self.assertEqual(f.feed(b'end\nAT\n'),[b'AT\n'])

    def test_idle(self):
        f=Framer('Idle')
        f.feed(b'a')
        f.feed(b'b')
        self.assertEqual(f.idle_frame(),b'ab')
        self.assertEqual(f.idle_frame(),b'')

    def test_per_port_global_cap(self):
        e=AutoResponseEngine([AutoResponseRule(match_pattern='AT',response='OK')],maximum_rate=2)
        for slot,count in [(0,1),(0,0),(1,1),(2,0)]:
            self.assertEqual(len(e.evaluate(b'AT','AT',now=1,slot=slot)),count)

    def test_echo(self):
        e=AutoResponseEngine([AutoResponseRule(match_pattern='AT',response='OK')])
        e.record_sent(b'AT',now=1,slot=0)
        self.assertFalse(e.evaluate(b'AT','AT',now=1,slot=0))
        self.assertTrue(e.evaluate(b'AT','AT',now=1,slot=1))
        e.forget(0)
        self.assertTrue(e.evaluate(b'AT','AT',now=1,slot=0))

    def test_tx(self):
        w=SerialWorker()
        self.assertTrue(w.request_write(b'x'*1048576))
        self.assertFalse(w.request_write(b'y'))
        w.cancel_pending()
        self.assertEqual(w.pending_bytes,0)
        for _ in range(512):
            self.assertTrue(w.request_write(b'1'))
        self.assertFalse(w.request_write(b'2'))
        w.request_close()
        self.assertEqual(w.pending_bytes,0)
        self.assertEqual(list(w._commands),[('close',None)])

    def test_log_parts(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'test.jsonl'
            old=p.with_name('test.part0001.jsonl')
            old.write_bytes(b'old')
            v=Volumes(p,12,lambda *a:None)
            v.write('{"a":"中"}\n{"b":1}\n')
            v.flush()
            v.close()
            self.assertEqual(old.read_bytes(),b'old')
            self.assertEqual(p.read_text('utf8'),'{"a":"中"}\n')
            self.assertEqual(p.with_name('test.part0002.jsonl').read_bytes(),b'{"b":1}\n')

    def test_settings(self):
        a=AppSettings(framing=dict(mode='CRLF'),log_policy=dict(size=50))
        a.binary_protocol.fields[0].labels='1=Ready'
        b=AppSettings.from_dict(a.to_dict())
        self.assertEqual(b.framing,a.framing)
        self.assertEqual(b.log_policy,a.log_policy)
        self.assertEqual(b.binary_protocol.fields[0].mapping()[1],'Ready')

    def test_parser(self):
        c=BinaryProtocolConfig(length_type='uint16',checksum='CRC16-CCITT',endian='Big')
        obs=[]
        parser=BinaryFrameParser(c,lambda *args:obs.append(args))
        a=example(c)
        valid=parser.feed(b'\xaa\x55\x0f\xff'+a[:-1]+bytes([a[-1]^1])+a)
        self.assertEqual(len(valid),1)
        self.assertEqual([r[1] for r in obs],['Length','Checksum error','OK'])
        self.assertEqual(list(fields(c,*obs[-1]))[2][1:3],(4,6))


class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w=MainWindow(ConfigManager(Path(tmp.name)))
        self.addCleanup(self.w.close)

    def test_example(self):
        f=self.w.inspector
        f.show_example()
        self.assertFalse(f.live.isChecked())
        self.assertEqual(f.detail.rowCount(),3)
        f.detail.setCurrentCell(1,0)
        self.assertIn('00000001',f.bits.text())
        f.live.setChecked(True)
        self.assertFalse(f.rows)

    def test_stream(self):
        f=self.w.inspector
        self.w.tabs.setCurrentWidget(f)
        f.source(1,'COM2')
        a=example(f.config)
        f.receive(0,a)
        f.receive(1,a[:3])
        f.pump()
        self.assertFalse(f.rows)
        f.receive(1,a[3:]+a)
        f.pump()
        f.refresh()
        self.assertEqual(f.listing.rowCount(),2)
        f.source(2,'COM3')
        self.assertFalse(f.rows)

    def test_reply(self):
        w=self.w
        ui=w.auto_response
        ui.set_rules([AutoResponseRule(match_pattern='AT',response='OK',delay_ms=40,cooldown_ms=0)])
        ui.framing.setCurrentIndex(ui.framing.findData('CRLF'))
        ui.enable_engine.setChecked(True)
        with patch.object(w,'_send_response_payload') as send:
            w._evaluate_auto_response(b'A','A')
            w._evaluate_auto_response(b'T\r\nAT\r\n','')
            self.assertEqual(len(w._delays),2)
            ui.enable_engine.setChecked(False)
            QTest.qWait(90)
            send.assert_not_called()
            ui.enable_engine.setChecked(True)
            for slot in (0,1):
                w._evaluate_auto_response(b'AT\r\n','',slot)
            w._end_session(0)
            QTest.qWait(100)
            send.assert_called_once_with(b'OK',1)


    def test_invalid_draft(self):
        self.w.protocol_designer.header_edit.clear()
        self.assertEqual(self.w._collect_settings().binary_protocol.header, "AA 55")
        a=AppSettings.from_dict(dict(binary_protocol=dict(header="ZZ")))
        self.assertEqual(a.binary_protocol.header,"AA 55")

    def test_marker_invalid_disables(self):
        ui=self.w.auto_response
        ui.framing.setCurrentIndex(ui.framing.findData('Markers'))
        ui.enable_engine.setChecked(True)
        ui.head.setText("A")
        self.assertFalse(self.w.response_engine.enabled)
        ui.head.setText("AA")
        self.assertTrue(self.w.response_engine.enabled)
