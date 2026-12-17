"""Individually selectable byte representations and checksum results."""
from . import theme
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
    QScrollArea, QToolButton, QVBoxLayout, QWidget,
)


class CopyButton(QToolButton):
    def __init__(self, name):
        super().__init__()
        self.setAccessibleName('Copy ' + name)
        self.setToolTip('Copy ' + name)
        self.setFixedSize(26, 26)
        self.setCursor(Qt.PointingHandCursor)
        self.feedback = QTimer(self, singleShot=True)
        self.feedback.timeout.connect(self.update)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        active = self.underMouse() or self.hasFocus()
        if active:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(theme.tone('hover')))
            painter.drawRoundedRect(self.rect(), 5, 5)
        if self.feedback.isActive():
            painter.setPen(QPen(QColor(theme.tone('accent')), 2))
            painter.drawLine(6, 13, 11, 18)
            painter.drawLine(11, 18, 20, 8)
        else:
            painter.setPen(QPen(QColor(theme.tone('text') if active else theme.tone('muted')), 1.4))
            painter.setBrush(QColor(theme.tone('hover') if active else theme.tone('input')))
            painter.drawRoundedRect(10, 6, 10, 11, 2, 2)
            painter.drawRoundedRect(6, 10, 10, 11, 2, 2)


class ResultCard(QFrame):
    def __init__(self, name, accent=None):
        super().__init__()
        self.setObjectName('resultCard')
        theme.local(self, """
            QFrame#resultCard {background:@surface; border:1px solid @line; border-radius:8px}
            QLabel {color:@muted; background:transparent; font: 10pt 'Segoe UI'}
            QLineEdit, QPlainTextEdit {background:transparent; border:none; padding:0;
                                       color:@text; font:11pt Consolas}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 5, 6, 5)
        layout.setSpacing(0)
        row = QHBoxLayout()
        layout.addLayout(row)
        label = QLabel(name)
        self.field = QLineEdit(readOnly=True)
        self.field.setAccessibleName(name)
        self.field.setMinimumWidth(0)
        self.button = CopyButton(name)
        self.button.clicked.connect(self.copy)
        if accent:
            row.addWidget(label, 1)
            row.addWidget(self.button)
            theme.local(self.field, f"color:{accent}; font:bold 15pt Consolas")
            layout.addWidget(self.field)
        else:
            label.setMinimumWidth(58)
            row.addWidget(label)
            row.addWidget(self.field, 1)
            row.addWidget(self.button)
        self.detail = None
        self.value = ''

    def display(self, value, multiline=False):
        self.value = value
        self.button.feedback.stop()
        self.button.update()
        self.setVisible(bool(value))
        self.field.setVisible(not multiline)
        if multiline and self.detail is None:
            self.detail = QPlainTextEdit(readOnly=True)
            self.detail.setAccessibleName(self.field.accessibleName())
            self.detail.setMinimumHeight(58)
            self.layout().addWidget(self.detail, 1)
        if self.detail is not None:
            self.detail.setVisible(multiline)
            self.detail.setPlainText(value if multiline else '')
        self.field.setText('' if multiline else value)
        self.field.setCursorPosition(0)

    def copy(self):
        if self.value:
            QApplication.clipboard().setText(self.value)
            self.button.feedback.start(950)
            self.button.update()


class ResultsPanel(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setMinimumHeight(95)
        self.setFrameShape(QFrame.NoFrame)
        container = QWidget()
        self.setWidget(container)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        self.cards = {}
        for names in [('Sum8', 'XOR8', 'CRC16-MODBUS', 'CRC16-CCITT'),
                      ('HEX', 'UTF-8', 'float32', 'float64'), ('Bits',), ('C array',)]:
            row = QHBoxLayout()
            row.setSpacing(7)
            layout.addLayout(row, 2)
            if names[0] == 'HEX':
                self.formats = row
            for name in names:
                accent = None
                if name in ('Sum8', 'XOR8'):
                    accent = '@blue'
                elif name.startswith('CRC'):
                    accent = '@accent'
                card = ResultCard(name, accent)
                self.cards[name] = card
                row.addWidget(card, 1)
        self.message = QLineEdit(readOnly=True)
        theme.local(self.message, 'color:@amber; padding:8px')
        layout.addWidget(self.message)
        self.clear()

    def clear(self):
        self.display({})

    def display(self, values, size=0, error=''):
        long_input = size > 8
        self.widget().layout().setStretch(0, 0 if long_input else 3)
        wide_word = 4 < size <= 8
        self.formats.setDirection(QHBoxLayout.TopToBottom if wide_word else QHBoxLayout.LeftToRight)
        for name, card in self.cards.items():
            card.display(values.get(name, ''), long_input and name in ('HEX', 'UTF-8', 'Bits', 'C array'))
        self.message.setVisible(bool(error))
        self.message.setText(error)
        self.message.setCursorPosition(0)
