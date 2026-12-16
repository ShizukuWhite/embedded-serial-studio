"""Offline conversions. All output describes the same byte sequence."""
import re
import struct
from PySide6.QtWidgets import (QWidget,QComboBox,QPlainTextEdit,QPushButton,QVBoxLayout,
    QHBoxLayout,QLabel,QApplication,QCheckBox,QGridLayout)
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
    result={'HEX':data.hex(' ').upper(),'UTF-8':repr(data.decode(errors='replace')),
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
        self.input.setMaximumHeight(110)
        layout.addWidget(self.input)
        self.register=QWidget()
        grid=QGridLayout(self.register)
        self.bits=[]
        for bit in range(32):
            box=QCheckBox(str(bit))
            box.clicked.connect(self.change_bits)
            grid.addWidget(box,(31-bit)//8,7-bit%8)
            self.bits.append(box)
        layout.addWidget(self.register)
        self.output=QPlainTextEdit(readOnly=True)
        layout.addWidget(self.output)
        self.mode.currentIndexChanged.connect(self.update_values)
        self.order.currentIndexChanged.connect(self.update_values)
        self.input.textChanged.connect(self.update_values)
        self.update_values()

    def copy(self,key):
        if self.values:
            QApplication.clipboard().setText(self.values[key])

    def change_bits(self):
        value=sum(1<<i for i,b in enumerate(self.bits) if b.isChecked())
        raw=value.to_bytes(self.size,self.endian)
        self.mode.setCurrentIndex(0)
        self.input.setPlainText(raw.hex(' ').upper())

    def update_values(self):
        self.values={}
        self.endian=('little','big')[self.order.currentIndex()]
        self.register.hide()
        try:
            text=self.input.toPlainText()
            if len(text)>65536:
                raise ValueError('Input exceeds 64 KiB')
            data=unpack_input(self.mode.currentText(),text,self.endian)
            if not data:
                self.output.clear()
                return
            self.values=describe(data,self.endian)
            self.size=len(data)
            if len(data)<=4:
                value=int.from_bytes(data,self.endian)
                for i,b in enumerate(self.bits):
                    b.setEnabled(i<8*len(data))
                    b.setChecked(bool(value & (1<<i)))
                self.register.show()
            self.output.setPlainText('\n\n'.join(f'{k}    {v}' for k,v in self.values.items()))
        except (ValueError,OverflowError,struct.error) as exc:
            self.output.setPlainText(str(exc))

