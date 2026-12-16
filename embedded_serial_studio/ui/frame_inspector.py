"""Bounded live or offline inspection of the applied binary protocol."""
from collections import deque
import struct
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWidgets import (QWidget,QLabel,QPushButton,QLineEdit,QCheckBox,
    QTableWidget,QTableWidgetItem,QVBoxLayout,QHBoxLayout,QHeaderView,
    QAbstractItemView,QTextBrowser,QApplication)
from embedded_serial_studio.protocol.binary_parser import BinaryFrameParser
from embedded_serial_studio.protocol.binary_config import BinaryProtocolConfig,TYPE_FORMATS
from embedded_serial_studio.protocol.checksums import calculate


def example(c):
    order = c.endian.lower()
    length = c.payload_size
    if c.length_includes != 'Payload':
        length += c.checksum_size
    if c.length_includes == 'Whole Frame':
        length += len(c.header_bytes)+c.length_size
    length_bytes = length.to_bytes(c.length_size,order) if c.length_size else b''
    data = b''.join(struct.pack(c.endian_prefix+TYPE_FORMATS[f.data_type],i%100+1)
                    for i,f in enumerate(c.fields))
    body = c.header_bytes+length_bytes+data
    region = {'Payload':data,'Length + Payload':length_bytes+data}.get(c.checksum_scope,body)
    return body+calculate(c.checksum,region).to_bytes(c.checksum_size,order)


def fields(c,raw,status,expected):
    pos = len(c.header_bytes)
    yield 'Header',0,pos,'HEX',c.header_bytes.hex(' ').upper()
    if c.length_size:
        end = pos+c.length_size
        yield 'Length',pos,end,c.length_type,str(int.from_bytes(raw[pos:end],c.endian.lower()))
        pos=end
    if status=='Length':
        return
    for f in c.fields:
        v=struct.unpack_from(c.endian_prefix+TYPE_FORMATS[f.data_type],raw,pos)[0]
        value=format(v*f.scale+f.offset,'.12g')
        if v in f.mapping():
            value+=' · '+f.mapping()[v]
        yield f.name,pos,pos+f.size,f.data_type,value
        pos+=f.size
    if c.checksum_size:
        actual=int.from_bytes(raw[pos:],c.endian.lower())
        yield 'Checksum',pos,len(raw),c.checksum,f'0x{actual:X} / 0x{expected:X}'


class FrameInspector(QWidget):
    def __init__(self,translator):
        super().__init__()
        self.trx = translator.text
        self.slot = None
        self.source_name = ""
        self.title = QLabel()
        self.title.setTextFormat(Qt.PlainText)
        self.title.setStyleSheet('color:#81d4fa;font-weight:600')
        self.live = QCheckBox('Live RX')
        self.live.setChecked(True)
        self.follow = QCheckBox('Follow latest')
        self.follow.setChecked(True)
        self.diff = QCheckBox('Compare previous')
        self.diff.setChecked(True)
        clear = QPushButton('Clear')
        self.entry = QLineEdit()
        self.entry.setPlaceholderText('Paste RX bytes (HEX)')
        self.entry.setMaxLength(262144)
        self.sample = QPushButton('Example')
        parse = QPushButton('Decode HEX')
        parse.setProperty('accent',True)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.listing = self.table(['#','Time','Bytes','Status','HEX'],4)
        self.detail = self.table(['Field','Offset','Type','HEX','Value'],4)
        self.listing.setMinimumHeight(96)
        self.detail.setMinimumHeight(118)
        self.hexview = QTextBrowser()
        self.hexview.setFixedHeight(66)
        self.hexview.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.bits = QLineEdit()
        self.bits.setReadOnly(True)
        self.bits.setFont(self.hexview.font())
        self.bits.setStyleSheet('color:#8bd5ca')
        copy = QPushButton('Copy HEX')
        layout=QVBoxLayout(self)
        def row(*items):
            bar=QHBoxLayout()
            for item in items:
                if item is None:
                    bar.addStretch()
                else:
                    bar.addWidget(item)
            layout.addLayout(bar)
        self.guide = QLabel("Frames follow the binary layout applied in Protocol. Use Validate & Apply after edits. Live RX shares the Data Plot port. Try Example or paste HEX offline.")
        self.guide.setWordWrap(True)
        self.guide.setStyleSheet("color:#b7d4ff; background:#212b40; padding:8px; border-radius:6px")
        self.edit_protocol = QPushButton("Edit protocol")
        self.edit_protocol.setMaximumWidth(145)
        row(self.guide, self.edit_protocol)
        row(self.title,None,self.live,self.follow,self.diff,clear)
        row(self.entry,self.sample,parse)
        layout.addWidget(self.summary)
        layout.addWidget(self.listing,2)
        layout.addWidget(self.hexview)
        layout.addWidget(self.detail,3)
        row(self.bits,copy)
        self.rows = deque()
        self.snapshot=[]
        self.queue = bytearray()
        self.selected = None
        self.timer = QTimer(self)
        self.timer.setInterval(12)
        self.timer.timeout.connect(self.pump)
        self.paint_timer = QTimer(self)
        self.paint_timer.setInterval(125)
        self.paint_timer.timeout.connect(self.paint_pending)
        self.listing.currentCellChanged.connect(self.select)
        self.detail.currentCellChanged.connect(self.highlight)
        self.live.toggled.connect(self.change_mode)
        self.follow.toggled.connect(self.refresh)
        self.diff.toggled.connect(self.refresh)
        clear.clicked.connect(self.clear)
        parse.clicked.connect(self.offline)
        self.entry.returnPressed.connect(self.offline)
        self.sample.clicked.connect(self.show_example)
        copy.clicked.connect(self.copy)
        self.configure(BinaryProtocolConfig())

    @staticmethod
    def table(labels,stretch):
        t=QTableWidget(0,len(labels))
        t.setHorizontalHeaderLabels(labels)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setAlternatingRowColors(True)
        t.setShowGrid(False)
        t.verticalHeader().hide()
        t.verticalHeader().setDefaultSectionSize(26)
        t.horizontalHeader().setSectionResizeMode(stretch,QHeaderView.Stretch)
        for i,n in enumerate(([68,120,70,140] if labels[0]=='#' else [120,80,130,165])):
            t.setColumnWidth(i,n)
        return t

    def configure(self,c):
        self.config=c
        self.parser=BinaryFrameParser(c,self.capture)
        self.clear()

    def source(self,slot,name):
        self.source_name = name
        self.title.setToolTip(name)
        self.title.setText((self.source_name or self.trx("No RX source")) if self.live.isChecked() else self.trx("Offline HEX"))
        if slot != self.slot:
            self.slot=slot
            self.clear()

    def active(self,on):
        self.reset_stream()
        if on:
            self.timer.start()
            self.paint_timer.start()
            self.refresh()
        else:
            self.timer.stop()
            self.paint_timer.stop()

    def change_mode(self, live):
        if live:
            self.clear()
        else:
            self.reset_stream()
        self.refresh()

    def reset_stream(self):
        self.parser.reset()
        self.queue.clear()

    def clear(self):
        self.reset_stream()
        self.rows.clear()
        self.snapshot=[]
        self.selected=None
        self.frozen=False
        self.total=self.errors=self.skipped=self.memory=0
        self.parser.discarded_bytes=0
        self.listing.setRowCount(0)
        self.detail.setRowCount(0)
        self.hexview.clear()
        self.bits.clear()
        self.refresh()

    def receive(self,slot,data):
        if self.timer.isActive() and self.live.isChecked() and self.slot==slot:
            if len(self.queue)+len(data)>2097152:
                self.skipped+=len(self.queue)
                self.reset_stream()
            self.queue.extend(data)

    def pump(self):
        if self.queue:
            chunk=bytes(self.queue[:2048])
            del self.queue[:2048]
            self.parser.feed(chunk)
            self.dirty=True

    def capture(self,raw,status,expected):
        self.total+=1
        self.errors+=int(status!='OK')
        self.memory+=len(raw)
        stamp=datetime.now().strftime('%H:%M:%S.%f')[:-3]
        self.rows.appendleft((self.total,stamp,raw,status,expected))
        while len(self.rows)>128 or (self.memory>2097152 and len(self.rows)>1):
            self.memory-=len(self.rows.pop()[2])
        self.dirty=True

    def show_example(self):
        try:
            self.entry.setText(example(self.config).hex(' ').upper())
            self.offline()
        except (OverflowError, ValueError) as exc:
            self.summary.setText(str(exc))

    def offline(self):
        try:
            data=bytes.fromhex(self.entry.text())
            if not data:
                raise ValueError
        except ValueError:
            self.summary.setText(self.trx('Invalid HEX'))
            return
        self.live.setChecked(False)
        self.follow.setChecked(True)
        self.clear()
        self.parser.feed(data)
        self.refresh()

    def paint_pending(self):
        if self.dirty:
            self.refresh()

    def refresh(self):
        self.dirty=False
        self.title.setText((self.source_name or self.trx("No RX source")) if self.live.isChecked() else self.trx("Offline HEX"))
        c=self.config
        tr=self.trx
        stats = tr("Header {header}  ·  {order}  ·  Length {length}  ·  {count} fields ({size} B)  ·  Checksum {check}",
                   header=c.header_bytes.hex(" ").upper(), order=tr(c.endian), length=tr(c.length_type),
                   count=len(c.fields), size=c.payload_size, check=tr(c.checksum)) + "\n"
        stats+=tr('Frames {n}   Errors {e}   Discarded {d} B   Skipped {s} B',
                  n=self.total,e=self.errors,d=self.parser.discarded_bytes,s=self.skipped)
        if not self.rows:
            stats+='   '+tr('Waiting for a complete frame')
        self.summary.setText(stats)
        if not self.rows:
            return
        if self.follow.isChecked() or self.selected is None:
            self.selected=self.rows[0][0]
        index=next((i for i,r in enumerate(self.rows) if r[0]==self.selected),len(self.rows)-1)
        if self.frozen and not self.follow.isChecked():
            self.render(next((i for i,r in enumerate(self.snapshot) if r[0]==self.selected),0))
            return
        self.frozen=not self.follow.isChecked()
        self.snapshot=list(self.rows)
        t=self.listing
        t.blockSignals(True)
        t.setUpdatesEnabled(False)
        t.setRowCount(len(self.rows))
        for i,(num,stamp,raw,status,_) in enumerate(self.rows):
            label=tr('Length error' if status=='Length' else status)
            for j,value in enumerate([str(num),stamp,str(len(raw)),label,raw[:40].hex(' ').upper()]):
                item=t.item(i,j)
                if item is None:
                    item=QTableWidgetItem()
                    t.setItem(i,j,item)
                item.setText(value)
                if j==3:
                    item.setForeground(QColor('#a6da95' if status=='OK' else '#ed8796'))
        t.setCurrentCell(index,0)
        t.setUpdatesEnabled(True)
        t.blockSignals(False)
        self.render(index)

    def select(self,row,*_):
        if 0<=row<len(self.snapshot):
            self.selected=self.snapshot[row][0]
            self.frozen=True
            self.follow.blockSignals(True)
            self.follow.setChecked(False)
            self.follow.blockSignals(False)
            self.render(row)

    def render(self,index):
        num,_,self.raw,status,expected=self.snapshot[index]
        self.selected=num
        self.prev=self.snapshot[index+1][2] if index+1<len(self.snapshot) and self.diff.isChecked() else b''
        self.spans=list(fields(self.config,self.raw,status,expected))
        t=self.detail
        selected=max(0,min(t.currentRow(),len(self.spans)-1))
        t.blockSignals(True)
        t.setRowCount(len(self.spans))
        for i,(name,a,b,kind,value) in enumerate(self.spans):
            chunk=self.raw[a:b]
            changed=self.prev and chunk!=self.prev[a:b]
            bad=status!='OK' and i==len(self.spans)-1
            if i==0 or (a==len(self.config.header_bytes) and self.config.length_size) or (i==len(self.spans)-1 and self.config.checksum_size):
                name=self.trx(name)
            for j,v in enumerate((name,str(a),kind,chunk.hex(' ').upper(),value)):
                item=QTableWidgetItem(v)
                if bad or changed:
                    item.setForeground(QColor('#ed8796' if bad else '#eed49f'))
                if name==self.trx('Checksum'):
                    item.setToolTip(self.trx('Received / expected'))
                t.setItem(i,j,item)
        t.setCurrentCell(selected,0)
        t.blockSignals(False)
        self.highlight(selected)

    def highlight(self,row,*_):
        if row<0 or row>=len(self.spans):
            return
        _,a,b,_,_=self.spans[row]
        lo=max(0,a-48)
        hi=min(len(self.raw),b+64)
        parts=['…'] if lo else []
        for i in range(lo,hi):
            changed=i<len(self.prev) and self.raw[i]!=self.prev[i]
            style='background-color:#0969ad;color:white' if a<=i<b else ('color:#eed49f' if changed else 'color:#93a8bc')
            parts.append(f'<span style="{style}">{self.raw[i]:02X}</span>')
        if hi<len(self.raw):
            parts.append('…')
        self.hexview.setHtml(' '.join(parts))
        self.bits.setText(f'[{a}:{b}]  '+'  '.join(f'{v:08b}' for v in self.raw[a:b]))
        self.bits.setCursorPosition(0)

    def copy(self):
        if self.rows:
            QApplication.clipboard().setText(self.raw.hex(' ').upper())

