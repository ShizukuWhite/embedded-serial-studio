"""One keyboard-accessible canvas for a fixed-width word, MSB first."""
from . import theme
from PySide6.QtCore import Qt, QRectF, Signal
from PySide6.QtGui import QPainter, QColor, QFont, QPen
from PySide6.QtWidgets import QWidget


class BitStrip(QWidget):
    changed = Signal()
    command = Signal(str)

    def __init__(self):
        super().__init__()
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setAccessibleName("Register bits")
        self.setCursor(Qt.PointingHandCursor)
        self.hover = self.anchor = self.cursor_bit = self.press = None
        self.load(0, 32)

    def load(self, value, width):
        if getattr(self, 'width_bits', None) != width:
            self.anchor = self.cursor_bit = self.press = self.hover = None
        self.value, self.width_bits = value, width
        self.cols = min(16,width)
        self.rows = (width+15)//16
        self.setFixedHeight(16+54*self.rows)
        self.setAccessibleDescription(f"{width} bits, 0x{value:X}")
        self.update()

    @property
    def span(self):
        if self.anchor is None:
            return 0,self.width_bits-1
        return min(self.anchor,self.cursor_bit),max(self.anchor,self.cursor_bit)

    def select(self,first=None,last=None):
        self.anchor = first
        self.cursor_bit = first if last is None else last
        self.changed.emit()
        self.update()

    def cell(self,bit):
        row = self.rows-1-bit//16
        col = self.cols-1-bit%16
        pitch = (self.width()-40-12*(self.cols//4-1))/self.cols
        return QRectF(20+col*pitch+12*(col//4),8+row*54,pitch,50)

    def hit(self,pos):
        for bit in range(self.width_bits):
            if self.cell(bit).contains(pos):
                return bit
        return None

    def mousePressEvent(self,event):
        if event.button()!=Qt.LeftButton:
            return
        bit=self.hit(event.position())
        if bit is None:
            self.select()
        elif event.modifiers() & Qt.ShiftModifier and self.anchor is not None:
            self.select(self.anchor,bit)
        else:
            self.press=bit
            self.select(bit)

    def mouseMoveEvent(self,event):
        bit=self.hit(event.position())
        if bit!=self.hover:
            self.hover=bit
            self.update()
        if self.press is not None and bit is not None:
            self.select(self.press,bit)

    def mouseReleaseEvent(self,event):
        if event.button()!=Qt.LeftButton or self.press is None:
            return
        start,self.press=self.press,None
        end=self.hit(event.position())
        if end is not None:
            self.select(start,end)
            if start==end:
                self.command.emit('flip')

    def leaveEvent(self,event):
        self.hover=None
        self.update()

    def keyPressEvent(self,event):
        key=event.key()
        if event.modifiers() & Qt.ControlModifier:
            if key==Qt.Key_A:
                self.select()
                return
            return super().keyPressEvent(event)
        steps={Qt.Key_Left:1,Qt.Key_Right:-1,Qt.Key_Up:16,Qt.Key_Down:-16}
        if key in steps:
            dest=0 if self.cursor_bit is None else self.cursor_bit+steps[key]
            dest=min(self.width_bits-1,max(0,dest))
            self.select(self.anchor if self.anchor is not None and event.modifiers() & Qt.ShiftModifier else dest,dest)
        elif key==Qt.Key_Escape:
            self.select()
        elif key in (Qt.Key_0,Qt.Key_1,Qt.Key_Space):
            self.command.emit({Qt.Key_0:'zero',Qt.Key_1:'ones',Qt.Key_Space:'flip'}[key])
        else:
            super().keyPressEvent(event)

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(theme.tone('input')))
        p.setPen(QColor(theme.tone('accent') if self.hasFocus() else theme.tone('line')))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1,1,-1,-1),10,10)
        a,b=self.span
        for i in range(self.width_bits):
            rect=self.cell(i)
            selected=self.anchor is not None and a<=i<=b
            if selected or i==self.hover:
                p.fillRect(rect,QColor(theme.tone('tint') if selected else theme.tone('hover')))
            if i%4==3 and i%16!=self.cols-1 and i+1<self.width_bits:
                p.fillRect(QRectF(rect.left()-6,rect.top()+7,1,36),QColor(theme.tone('line')))
            font=QFont('Consolas')
            font.setPixelSize(12)
            p.setFont(font)
            p.setPen(QColor(theme.tone('text') if selected else theme.tone('muted')))
            p.drawText(rect.adjusted(0,0,0,-32),Qt.AlignCenter,str(i))
            on=self.value & (1<<i)
            font.setPixelSize(23)
            font.setBold(bool(on))
            p.setFont(font)
            p.setPen(QColor(theme.tone('accent') if on else theme.tone('text') if selected else theme.tone('muted')))
            p.drawText(rect.adjusted(0,15,0,-2),Qt.AlignCenter,'1' if on else '0')
            if selected:
                p.fillRect(QRectF(rect.left(),rect.bottom()-2,rect.width(),2),QColor(theme.tone('accent')))
        p.end()
