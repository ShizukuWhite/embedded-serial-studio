"""One selected listener and at most one outstanding RTU query."""
from time import monotonic
import struct
import re
from . import theme
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QLineEdit,QSpinBox,
    QPushButton,QComboBox,QMessageBox,QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView)
from embedded_serial_studio.protocol.modbus import Matcher,request,decode,seal


class Rtu(QWidget):
    def __init__(self,owner):
        super().__init__()
        self.owner=owner
        self.t=owner.translator.text
        self.slot=None
        self.pending=None
        self.polling=False
        self.deadline=QTimer(self,singleShot=True)
        self.deadline.timeout.connect(self.timeout)
        self.next=QTimer(self,singleShot=True)
        self.next.timeout.connect(self.send)
        layout=QVBoxLayout(self)
        def row(*items):
            bar=QHBoxLayout()
            for item in items:
                bar.addWidget(QLabel(item) if isinstance(item,str) else item)
            layout.addLayout(bar)
        def button(name,fn):
            b=QPushButton(name)
            b.clicked.connect(fn)
            return b
        def number(lo,hi,value):
            b=QSpinBox()
            b.setRange(lo,hi)
            b.setValue(value)
            return b
        guide = QLabel("Select a port and function, then enter the zero-based address from the device manual. TX includes CRC. Try Simulate read without a device.")
        guide.setWordWrap(True)
        theme.local(guide, "color:@blue; background:@info; padding:9px; border-radius:6px")
        layout.addWidget(guide)
        self.target=QComboBox()
        self.target.setMinimumWidth(175)
        self.target.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        shared = owner.oscilloscope.input_source_combo
        self.target.setModel(shared.model())
        self.target.activated.connect(shared.setCurrentIndex)
        self.fn=QComboBox()
        for code,name in [(3,'03 · Read holding'),(4,'04 · Read input'),
                          (6,'06 · Write single'),(16,'10 · Write multiple')]:
            self.fn.addItem(name,code)
        self.words_hint = QLabel()
        self.words_hint.setWordWrap(True)
        theme.local(self.words_hint, "color:@muted")
        self.unit=number(1,247,1)
        self.address=number(0,65535,0)
        self.count=number(1,125,2)
        self.words=QLineEdit('123')
        self.wait=number(50,30000,1000)
        self.period=number(100,60000,1000)
        self.tx=QLineEdit(readOnly=True)
        self.rx=QLineEdit()
        self.note=QLabel()
        self.note.setWordWrap(True)
        self.stats=QLabel()
        self.order=QComboBox()
        self.order.addItems(['ABCD','CDAB','BADC','DCBA'])
        self.table=QTableWidget(0,5)
        self.table.setHorizontalHeaderLabels(['Address / +i','HEX','uint16','int16','float32'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.once=button('Send once',self.send)
        self.poll=button('Poll reads',self.begin)
        form = QGridLayout()
        layout.addLayout(form)
        for line, pairs in enumerate([
            [('Port', self.target), ('Unit ID', self.unit), ('Function', self.fn)],
            [('Address', self.address), ('Registers', self.count), ('Write values', self.words)],
            [('Timeout (ms)', self.wait), ('Interval (ms)', self.period), ('float32', self.order)]
        ]):
            for col, (title, field) in enumerate(pairs):
                form.addWidget(QLabel(title), line, 2 * col)
                form.addWidget(field, line, 2 * col + 1)
                form.setColumnStretch(2 * col + 1, 1)
        self.write_count = QLineEdit(readOnly=True)
        form.addWidget(self.write_count, 1, 3)
        layout.addWidget(self.words_hint)
        row('TX',self.tx,button('Preview',self.preview),self.once)
        row('RX',self.rx,button('Decode HEX',self.offline),button('Simulate read',self.simulate))
        row(self.poll,button('Stop',self.stop),self.stats,button('Reset stats',self.reset))
        row(self.note)
        layout.addWidget(self.table)
        self.order.currentIndexChanged.connect(self.render)
        self.rows=[]
        self.reset()
        self.fn.currentIndexChanged.connect(self.controls)
        self.translate()
        for widget in (self.unit,self.count,self.address):
            widget.valueChanged.connect(self.preview)
        self.words.textChanged.connect(self.preview)
        self.controls()

    def translate(self):
        for i, label in enumerate(("03 · Read holding", "04 · Read input", "06 · Write single", "10 · Write multiple")):
            self.fn.setItemText(i, self.t(label))
        self.target.setPlaceholderText(self.t("Add a serial port first"))
        self.hint()

    def hint(self):
        key = {3:"Read holding registers. Start with address 0 and 2 registers.",
               4:"Read input registers. Set the number of 16-bit registers.",
               6:"Enter one value, e.g. 123 or 0x7B. Sending requires confirmation.",
               16:"Separate values with spaces, e.g. 123 0x7B. The count follows the values."}
        self.words_hint.setText(self.t(key[self.fn.currentData()]))

    def reset(self):
        self.ok=self.failed=self.timeouts=self.crc=0
        self.update_stats()

    def update_stats(self):
        total=self.ok+self.failed+self.timeouts
        rate=f'{self.ok/total:.1%}' if total else '—'
        self.stats.setText(f'{rate}   OK {self.ok}   EX {self.failed}   T/O {self.timeouts}   CRC {self.crc}')

    def controls(self):
        idle=not self.pending and not self.polling
        read=self.fn.currentData() in (3,4)
        for item in (self.fn,self.unit,self.address,self.once,self.wait,self.period):
            item.setEnabled(idle)
        self.count.setEnabled(idle and read)
        self.count.setVisible(read)
        self.write_count.setVisible(not read)
        self.words.setEnabled(idle and not read)
        self.hint()
        self.poll.setEnabled(idle and read)
        self.preview()

    def source(self,slot,name):
        if self.slot!=slot:
            self.stop()
            self.slot=slot
            self.rows=[]
            self.rx.clear()
            self.render()
            self.reset()
        self.target.setCurrentIndex(self.target.findData(slot) if slot is not None else -1)
        self.target.setEnabled(self.target.count() > 0)

    def preview(self):
        try:
            fn=self.fn.currentData()
            words=[] if fn in (3,4) else [int(x,0) for x in re.split(r'[,\s]+',self.words.text().strip())]
            self.write_count.setText(str(len(words)))
            q=request(self.unit.value(),fn,self.address.value(),self.count.value(),words)
            self.tx.setText(q.hex(' ').upper())
            return q
        except ValueError as exc:
            self.write_count.clear()
            self.tx.setText(str(exc))
            return None

    def begin(self):
        if self.fn.currentData() in (3,4):
            self.polling=True
            self.send()

    def send(self):
        if self.pending:
            return
        q=self.preview()
        slot=self.slot
        if not q or slot is None or not self.isVisible():
            self.stop()
            self.note.setText(self.t('Check port and request'))
            return
        manager=self.owner._serial_for(slot)
        if not manager or not manager.is_connected:
            self.stop()
            self.note.setText(self.t('Disconnected'))
            return
        if q[1] in (6,16):
            if self.polling:
                self.stop()
                return
            self.confirming=True
            answer=QMessageBox.question(self,'Modbus RTU',
                self.t('Write registers?')+f'\n{manager.port} · ID {q[0]} · {self.address.value()}\n'+q.hex(' ').upper(),
                QMessageBox.Yes|QMessageBox.Cancel,QMessageBox.Cancel)
            if answer!=QMessageBox.Yes or not self.confirming or slot!=self.slot or not manager.is_connected:
                return
        self.pending=Matcher(q)
        self.started=monotonic()
        self.controls()
        self.note.setText(self.t('Waiting for response'))
        if not self.polling:
            self.rx.clear()
            self.rows=[]
            self.render()
        self.deadline.start(self.wait.value())
        if manager.write(q) is False:
            self.stop()
            self.note.setText(self.t('Send rejected'))

    def stop(self):
        self.confirming=False
        self.deadline.stop()
        self.next.stop()
        self.polling=False
        self.pending=None
        self.controls()
        self.note.setText(self.t('Stopped'))

    def hideEvent(self,event):
        self.stop()

    def finish(self):
        self.deadline.stop()
        self.pending=None
        self.update_stats()
        self.controls()
        if self.polling:
            self.next.start(self.period.value())

    def timeout(self):
        if self.pending:
            self.timeouts+=1
            self.note.setText(self.t('Timeout'))
            self.finish()

    def receive(self,slot,data):
        if slot!=self.slot or not self.pending:
            return
        before=self.pending.errors
        frame=self.pending.feed(data)
        self.crc+=self.pending.errors-before
        if frame:
            self.rx.setText(frame.hex(' ').upper())
            self.display(frame,self.address.value(),f'{(monotonic()-self.started)*1000:.1f} ms')
            if frame[1]&128:
                self.failed+=1
            else:
                self.ok+=1
            self.finish()

    def offline(self):
        if not self.pending and not self.polling:
            try:
                self.display(bytes.fromhex(self.rx.text()),None,'HEX')
            except ValueError as exc:
                self.rows=[]
                self.render()
                self.note.setText(str(exc))

    def simulate(self):
        if self.pending or self.polling:
            return
        q=self.preview()
        if not q or q[1] not in (3,4):
            self.note.setText(self.t('Select 03 or 04'))
            return
        n=self.count.value()
        frame=seal(q[:2]+bytes([2*n])+struct.pack(f'>{n}H',*range(100,100+n)))
        self.rx.setText(frame.hex(' ').upper())
        self.display(frame,self.address.value(),self.t('Simulate read'))

    def display(self,frame,base,info):
        kind,rows=decode(frame)
        self.relative=kind=='Response' and base is None
        self.rows=[(i+base if kind=='Response' and base is not None else i,v) for i,v in rows]
        self.note.setText(f'{info} · ID {frame[0]} · FC {frame[1]&127:02X} · {kind}'+
            (' · count' if kind in ('Request','Confirmation') else ''))
        self.render()

    def render(self):
        self.table.setRowCount(len(self.rows))
        for i,(address,value) in enumerate(self.rows):
            f=''
            if i%2==0 and i+1<len(self.rows):
                raw=struct.pack('>HH',value,self.rows[i+1][1])
                ordered=bytes(raw[ord(k)-65] for k in self.order.currentText())
                f=f'{struct.unpack(">f",ordered)[0]:.8g}'
            label='EX' if address is None else ('+' if self.relative else '')+str(address)
            for j,v in enumerate([label,f'{value:04X}',str(value),str(value if value<32768 else value-65536),f]):
                self.table.setItem(i,j,QTableWidgetItem(v))
