"""Register operations use the numeric word, independently of wire order."""
from . import theme
from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QSpinBox,QLineEdit,QApplication
from .bit_strip import BitStrip


def operate(value,width,op,amount=1,span=None):
    mask=(1<<width)-1
    if op in ('left','right'):
        return ((value<<amount) if op=='left' else (value>>amount)) & mask
    if op in ('rol','ror'):
        k=(amount if op=='rol' else -amount)%width
        return ((value<<k)|(value>>(width-k))) & mask
    lo,hi=span or (0,width-1)
    region=((1<<(hi-lo+1))-1)<<lo
    if op=='ones':
        return value | region
    if op=='zero':
        return value & ~region
    if op=='flip':
        return value ^ region
    raise ValueError(op)


class WordPanel(QWidget):
    commit=Signal(object)

    def __init__(self):
        super().__init__()
        layout=QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(7)
        head=QHBoxLayout()
        layout.addLayout(head)
        self.hex=QLabel()
        self.hex.setTextInteractionFlags(Qt.TextSelectableByMouse)
        theme.local(self.hex, "font: bold 22pt Consolas; color:@blue")
        self.info=QLabel()
        theme.local(self.info, "font: 11pt Consolas;color:@muted")
        head.addWidget(self.hex)
        head.addStretch()
        head.addWidget(self.info)
        self.strip=BitStrip()
        layout.addWidget(self.strip)
        self.strip.command.connect(self.apply)
        self.strip.changed.connect(self.describe)
        selection=QHBoxLayout()
        layout.addLayout(selection)
        self.field=QLabel()
        theme.local(self.field, "font: 10pt Consolas;color:@accent")
        selection.addWidget(self.field,1)
        self.number=QLineEdit()
        self.number.setPlaceholderText("0x42 / 66")
        self.number.setMaximumWidth(132)
        self.number.setMinimumWidth(85)
        self.number.returnPressed.connect(self.assign)
        selection.addWidget(self.number)
        def button(row,label,fn):
            b=QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)
            return b
        button(selection,'Apply value',self.assign)
        button(selection,'Copy mask',lambda:QApplication.clipboard().setText(self.mask))
        button(selection,'All bits',lambda:self.strip.select())
        for label,op in [('Set 0','zero'),('Set 1','ones'),('Invert','flip')]:
            button(selection,label,lambda _,o=op:self.apply(o))
        self.shift=shift=QHBoxLayout()
        layout.addLayout(shift)
        shift.addWidget(QLabel('Word shift'))
        self.amount=QSpinBox()
        self.amount.setRange(1,32)
        self.amount.setMinimumWidth(68)
        shift.addWidget(self.amount)
        for label,op in [('<<  SHL','left'),('SHR  >>','right'),('ROL','rol'),('ROR','ror')]:
            b=button(shift,label,lambda _,o=op:self.apply(o))
            if op in ('left','right'):
                b.setProperty('accent',True)
        shift.addStretch()
        self.hint=QLabel('Click to flip · Drag to select · 0 / 1 to set · Space to invert · Esc for all')
        theme.local(self.hint, 'color:@muted')
        layout.addWidget(self.hint)

    def load(self,value,width):
        self.strip.load(value,width)
        self.amount.setMaximum(width)
        self.hex.setText(f'0x{value:0{width//4}X}')
        signed=value-(1<<width) if value & (1<<(width-1)) else value
        self.info.setText(f'{width} BIT    UINT  {value}    INT  {signed}')
        self.describe()

    def describe(self):
        s=self.strip
        a,b=s.span
        mask=((1<<(b-a+1))-1)<<a
        val=(s.value&mask)>>a
        self.mask=f'0x{mask:0{s.width_bits//4}X}'
        self.field.setText(f'[{b}:{a}]  {val}  ·  {self.mask}' if b-a<32 else f'[{b}:{a}]  {self.mask}')
        self.field.setToolTip(f'UINT {val}   HEX 0x{val:X}   MASK {self.mask}')
        self.number.clear()
        theme.local(self.number, "")

    def assign(self):
        s=self.strip
        a,b=s.span
        try:
            text=self.number.text().strip()
            n=int(text,10 if text.isdecimal() else 0)
            if not 0<=n<1<<(b-a+1):
                raise ValueError
        except ValueError:
            theme.local(self.number, "border:1px solid #ed8796")
            self.number.setToolTip(f'0 … {(1<<(b-a+1))-1}')
            self.number.selectAll()
            return
        value=operate(s.value,s.width_bits,'zero',span=s.span)|(n<<a)
        if value!=s.value:
            self.commit.emit(value)
        self.describe()

    def apply(self,op):
        s=self.strip
        new=operate(s.value,s.width_bits,op,self.amount.value(),s.span)
        if new!=s.value:
            self.commit.emit(new)
