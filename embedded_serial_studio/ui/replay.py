"""Offline JSONL replay. No connection to live TX, rules, counters or logs."""
import json
import sys
from datetime import datetime
from time import monotonic
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QWidget, QTabWidget, QPlainTextEdit, QComboBox, QLabel,
    QPushButton, QHBoxLayout, QVBoxLayout, QFileDialog)
from .oscilloscope_widget import OscilloscopeWidget
from .frame_inspector import FrameInspector


def record(line):
    obj = json.loads(line)
    if not isinstance(obj, dict) or obj.get("direction") not in ("RX","TX"):
        raise ValueError("Expected RX/TX JSONL")
    return (datetime.fromisoformat(obj["timestamp"]),str(obj["port"]),
            obj["direction"],bytes.fromhex(obj["raw_hex"]))


class Replay(QWidget):
    def __init__(self, translator):
        super().__init__()
        self.t = translator.text
        self.path = self.stream = None
        self.timer = QTimer(self,interval=12)
        self.timer.timeout.connect(self.tick)
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.speed = QComboBox()
        for speed in (.5,1,2,5,10):
            self.speed.addItem(f"{speed:g}×",speed)
        self.speed.setCurrentIndex(1)
        for title,fn in [('Open JSONL',self.choose),('Example',self.demo),('Play',self.play),
                         ('Pause',self.pause),('Rewind',self.rewind)]:
            button = QPushButton(title)
            button.clicked.connect(fn)
            bar.addWidget(button)
        bar.addWidget(self.speed)
        self.status = QLabel()
        bar.addWidget(self.status,1)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setMaximumBlockCount(3000)
        self.plot = OscilloscopeWidget()
        self.frames = FrameInspector(translator)
        self.frames.live.hide()
        self.frames.edit_protocol.hide()
        self.frames.guide.setText("Replay decodes RX on the selected port using the layout applied in Protocol.")
        self.frames.entry.hide()
        for b in self.frames.findChildren(QPushButton):
            if b.text() in ('Example','Decode HEX'):
                b.hide()
        self.tabs.addTab(self.log,'Monitor')
        self.tabs.addTab(self.plot,'Data Plot')
        self.tabs.addTab(self.frames,'Frames')
        self.tabs.currentChanged.connect(self.activate)
        self.source = self.plot.input_source_combo
        self.source.currentIndexChanged.connect(self.select)
        self.plot.parser_combo.currentIndexChanged.connect(self.rewind)
        self.activate()

    def activate(self):
        if self.tabs.currentWidget()==self.frames:
            self.frames.refresh()
        self.plot.set_view_active(self.isVisible() and self.tabs.currentWidget()==self.plot)

    def showEvent(self,event):
        self.activate()

    def hideEvent(self,event):
        self.pause()
        self.plot.set_view_active(False)

    def translate(self):
        for i,k in enumerate(('Monitor','Data Plot','Frames')):
            self.tabs.setTabText(i,self.t(k))
        self.plot.retranslate()
        self.frames.refresh()

    def configure(self,c):
        self.rewind()
        self.plot.set_binary_config(c)
        self.frames.configure(c)

    def demo(self):
        root=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parents[2]))
        self.plot.parser_combo.setCurrentIndex(self.plot.parser_combo.findData("Binary Custom"))
        self.load(root/'resources'/'sample.jsonl')

    def choose(self):
        name,_=QFileDialog.getOpenFileName(self,"JSONL","","JSON Lines (*.jsonl)")
        if name:
            self.load(Path(name))

    def load(self,path):
        self.rewind()
        self.path=path
        self.source.clear()
        self.status.setToolTip(str(path))
        self.play()

    def pause(self):
        self.timer.stop()
        self.frames.paint_pending()
        if self.stream:
            self.status.setText(f"{self.t('Paused')} · {self.count}")

    def rewind(self):
        self.timer.stop()
        if self.stream:
            self.stream.close()
        self.stream=None
        self.log.clear()
        self.plot.clear()
        self.frames.clear()
        self.status.setText(self.t('Ready') if self.path else self.t('Offline only'))

    def select(self):
        self.plot.clear()
        self.frames.source(self.source.currentData(),self.source.currentText())

    def play(self):
        if not self.path or self.timer.isActive():
            return
        if not self.stream:
            self.rewind()
            try:
                self.stream=self.path.open(encoding="utf-8-sig")
            except OSError as exc:
                self.status.setText(str(exc))
                return
            self.pending=self.start=None
            self.count=self.elapsed=0
        self.last_render=0
        self.last=monotonic()
        self.timer.start()

    def tick(self):
        now=monotonic()
        self.elapsed+=(now-self.last)*self.speed.currentData()
        self.last=now
        lines=[]
        try:
            while monotonic()-now<.008 and len(lines)<100:
                if self.pending is None:
                    line=self.stream.readline(4*1024*1024)
                    if not line:
                        self.pause()
                        self.stream.close()
                        self.stream=None
                        break
                    self.pending=record(line)
                stamp,port,direction,data=self.pending
                if self.start is None:
                    self.start=stamp
                if (stamp-self.start).total_seconds()>self.elapsed:
                    break
                self.count+=1
                self.pending=None
                if self.source.findData(port)<0:
                    self.source.addItem(port,port)
                lines.append(f"{stamp.isoformat(timespec='milliseconds')}  {port}  {direction}  "
                             +data[:128].hex(' ').upper()+(' …' if len(data)>128 else ''))
                if direction=='RX' and port==self.source.currentData():
                    self.plot.enqueue_data(data)
                    self.frames.parser.feed(data)
            self.status.setText(f"{self.t('Playing' if self.stream else 'Finished')} · {self.count}")
        except (OSError,ValueError,KeyError,TypeError,OverflowError,RecursionError) as exc:
            self.pause()
            self.stream.close()
            self.stream=None
            self.status.setText(f"{self.t('Invalid record')} #{self.count+1}")
            self.status.setToolTip(str(exc))
        if lines:
            self.log.appendPlainText('\n'.join(lines))
            if self.tabs.currentWidget()==self.frames and (not self.stream or now-self.last_render>.10):
                self.frames.paint_pending()
                self.last_render=now
