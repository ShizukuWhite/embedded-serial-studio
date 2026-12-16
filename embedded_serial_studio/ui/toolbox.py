"""Offline conversions. All output describes the same byte sequence."""
from PySide6.QtGui import QShortcut,QKeySequence
from PySide6.QtCore import Qt
from .word_panel import WordPanel
import re
import struct
from PySide6.QtWidgets import (QWidget,QComboBox,QPlainTextEdit,QPushButton,QVBoxLayout,
    QHBoxLayout,QLabel,QApplication)
from embedded_serial_studio.protocol.checksums import calculate


def unpack_input(mode,text,endian):
    if mode=='UTF-8':
        return text.encode()
    if mode in ('float32','float64'):
        return struct.pack(('<' if endian=='little' else '>')+('f' if mode=='float32' else 'd'),float(text))
    if mode=='C array':
        text=text.partition('{')[2].partition('}')[0] if '{' in text else text
        return bytes(int(x,0) for x in re.split(r'[\s,]+',text.strip(' ,\n')))
    if mode=='HEX':
        return bytes.fromhex(re.sub('0[xX]','',text.replace(',',' ')))
    if mode=='Bits':
        bits=''.join(text.split())
        if len(bits)%8 or set(bits)-set('01'):
            raise ValueError("Expected groups of 8 bits")
        return bytes(int(bits[i:i+8],2) for i in range(0,len(bits),8))
    size=int(mode[-2:])//8
    return int(text,0).to_bytes(size,endian,signed=mode.startswith('int'))


def describe(data,order):
    result={'HEX':data.hex(' ').upper(),'UTF-8':repr(data.decode(errors='backslashreplace')),
            'Bits':' '.join(f'{x:08b}' for x in data),
            'C array':'uint8_t data[] = { '+', '.join(f'0x{x:02X}' for x in data)+' };'}
    if len(data)<=8:
        result['Unsigned']=str(int.from_bytes(data,order))
        result['Signed']=str(int.from_bytes(data,order,signed=True))
    if len(data) in (4,8):
        fmt='f' if len(data)==4 else 'd'
        result[f'float{8*len(data)}']=str(struct.unpack(('<' if order=='little' else '>')+fmt,data)[0])
    for name in ('Sum8','XOR8','CRC16-MODBUS','CRC16-CCITT'):
        result[name]=f"0x{calculate(name,data):0{4 if name.startswith('CRC') else 2}X}"
    return result


class Toolbox(QWidget):
    def __init__(self):
        super().__init__()
        layout=QVBoxLayout(self)
        top=QHBoxLayout()
        layout.addLayout(top)
        self.mode=QComboBox()
        self.mode.addItems(['HEX','UTF-8','Bits','C array','float32','float64','uint16','int16','uint32','int32','uint64','int64'])
        self.order=QComboBox()
        self.order.addItems(['Little Endian','Big Endian'])
        top.addWidget(QLabel("Input"))
        top.addWidget(self.mode)
        top.addWidget(self.order)
        top.addStretch()
        for key in ('HEX','C array','Bits'):
            button=QPushButton('Copy '+key)
            button.clicked.connect(lambda _, k=key:self.copy(k))
            top.addWidget(button)
        self.input=QPlainTextEdit('00 00 80 3F')
        self.input.setFixedHeight(53)
        self.input.setStyleSheet("font: 12pt Consolas")
        layout.addWidget(self.input)
        self.register=WordPanel()
        self.register.commit.connect(self.change_bits)
        self.history=[]
        self.future=[]
        self.applying=False
        for label,seq,src,dst in [('Undo','Ctrl+Z',self.history,self.future),
                                  ('Redo','Ctrl+Y',self.future,self.history)]:
            button=QPushButton(label)
            button.clicked.connect(lambda _,a=src,b=dst:self.restore(a,b))
            self.register.shift.addWidget(button)
            shortcut=QShortcut(QKeySequence(seq),self.register)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda a=src,b=dst:self.restore(a,b))
        layout.addWidget(self.register)
        self.output=QPlainTextEdit(readOnly=True)
        self.output.setMinimumHeight(95)
        self.output.setStyleSheet("font: 10pt Consolas; color:#c0cde4; background:#151a27; padding:8px")
        layout.addWidget(self.output,1)
        self.mode.currentIndexChanged.connect(self.update_values)
        self.order.currentIndexChanged.connect(self.update_values)
        self.input.textChanged.connect(self.update_values)
        self.update_values()

    def copy(self,key):
        if self.values:
            QApplication.clipboard().setText(self.values[key])

    def snapshot(self):
        return self.mode.currentIndex(),self.input.toPlainText()

    def restore(self,src,dst):
        if src:
            dst.append(self.snapshot())
            self.replace(*src.pop())

    def replace(self,index,text):
        self.applying=True
        self.mode.blockSignals(True)
        self.mode.setCurrentIndex(index)
        self.mode.blockSignals(False)
        self.input.setPlainText(text)
        self.applying=False

    def change_bits(self,value):
        self.history.append(self.snapshot())
        del self.history[:-100]
        self.future.clear()
        self.replace(0,value.to_bytes(self.size,self.endian).hex(' ').upper())

    def update_values(self):
        self.values={}
        if not self.applying:
            self.history.clear()
            self.future.clear()
            self.register.strip.select()
        self.endian=('little','big')[self.order.currentIndex()]
        try:
            text=self.input.toPlainText()
            if len(text)>65536:
                raise ValueError('Input exceeds 64 KiB')
            data=unpack_input(self.mode.currentText(),text,self.endian)
            if not data:
                self.register.hide()
                self.output.clear()
                return
            self.values=describe(data,self.endian)
            self.size=len(data)
            self.register.setVisible(self.size<=8)
            if self.size<=8:
                self.register.load(int.from_bytes(data,self.endian),8*self.size)
            checks=('Sum8','XOR8','CRC16-MODBUS','CRC16-CCITT')
            lines=['     '.join(f'{k}  {self.values[k]}' for k in checks)]
            lines.extend(f'{k:<12} {v}' for k,v in self.values.items()
                         if k not in checks and k not in ('Unsigned','Signed'))
            self.output.setPlainText('\n'.join(lines))
        except (ValueError,OverflowError,struct.error) as exc:
            self.register.hide()
            self.output.setPlainText(str(exc))
