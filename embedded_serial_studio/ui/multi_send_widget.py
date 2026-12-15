"""Dynamic SSCOM-style reusable command list."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout, QHeaderView, QLineEdit, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from embedded_serial_studio.sending import MultiSendCommand


class MultiSendWidget(QWidget):
    send_requested = Signal(str, bool, str)

    def __init__(self) -> None:
        super().__init__()
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Name", "Content", "HEX", "Ending", "Shortcut", ""])
        header = self.table.horizontalHeader()
        header.setMinimumSectionSize(52)
        header.setSectionResizeMode(0, QHeaderView.Interactive)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        for column in (2, 3, 4, 5):
            header.setSectionResizeMode(column, QHeaderView.Fixed)
        for column, width in ((0, 120), (2, 60), (3, 140), (4, 90), (5, 100)):
            self.table.setColumnWidth(column, width)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
        add = QPushButton("Add Command"); remove = QPushButton("Remove Selected")
        row = QHBoxLayout(); row.addWidget(add); row.addWidget(remove); row.addStretch()
        layout = QVBoxLayout(self); layout.addLayout(row); layout.addWidget(self.table)
        add.clicked.connect(self.add_command); remove.clicked.connect(self.remove_selected)
        for index in range(16):
            self.add_command(MultiSendCommand(name=f"Command {index + 1}", shortcut=f"F{index + 1}" if index < 12 else ""))
        self._update_row_height()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.FontChange, QEvent.ApplicationFontChange, QEvent.StyleChange):
            if hasattr(self, "table"):
                QTimer.singleShot(0, self._update_row_height)

    def _update_row_height(self) -> None:
        height = 42
        if self.table.rowCount():
            height = max(height, *(self.table.cellWidget(0, column).sizeHint().height() + 8
                                   for column in (2, 3, 4, 5)))
            for column, minimum in ((2, 60), (3, 140), (5, 100)):
                control = self.table.cellWidget(0, column)
                self.table.setColumnWidth(column, max(minimum, control.sizeHint().width() + 8))
        self.table.verticalHeader().setMinimumSectionSize(height)
        self.table.verticalHeader().setDefaultSectionSize(height)

    def add_command(self, command: MultiSendCommand | bool = False) -> None:
        if not isinstance(command, MultiSendCommand):
            command = MultiSendCommand(name=f"Command {self.table.rowCount() + 1}")
        row = self.table.rowCount(); self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem(command.name))
        self.table.setItem(row, 1, QTableWidgetItem(command.content))
        hex_box = QCheckBox(); hex_box.setChecked(command.hex_mode); self.table.setCellWidget(row, 2, hex_box)
        ending = QComboBox(); ending.addItems(["No Ending", "CR", "LF", "CRLF"]); ending.setCurrentText(command.line_ending); self.table.setCellWidget(row, 3, ending)
        shortcut = QLineEdit(command.shortcut); shortcut.setMaximumWidth(80); self.table.setCellWidget(row, 4, shortcut)
        send = QPushButton("Send"); send.clicked.connect(lambda _checked=False, button=send: self._send_button(button)); self.table.setCellWidget(row, 5, send)
        translator = getattr(self.window(), "translator", None)
        if translator: translator.apply(send)
        if row == 0:
            self._update_row_height()

    def commands(self) -> list[MultiSendCommand]:
        result = []
        for row in range(self.table.rowCount()):
            result.append(MultiSendCommand(
                name=self.table.item(row, 0).text() if self.table.item(row, 0) else "",
                content=self.table.item(row, 1).text() if self.table.item(row, 1) else "",
                hex_mode=self.table.cellWidget(row, 2).isChecked(),
                line_ending=self.table.cellWidget(row, 3).currentText(),
                shortcut=self.table.cellWidget(row, 4).text(),
            ))
        return result

    def set_commands(self, commands: list[MultiSendCommand]) -> None:
        self.table.setRowCount(0)
        defaults = [MultiSendCommand(name=f"Command {index + 1}", shortcut=f"F{index + 1}" if index < 12 else "") for index in range(16)]
        for command in commands or defaults:
            self.add_command(command)

    def trigger_shortcut(self, key: str) -> bool:
        for row, command in enumerate(self.commands()):
            if command.shortcut.upper() == key.upper():
                self.send_requested.emit(command.content, command.hex_mode, command.line_ending)
                return True
        return False

    def remove_selected(self) -> None:
        rows = sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True)
        for row in rows:
            self.table.removeRow(row)

    def _send_button(self, button: QPushButton) -> None:
        for row in range(self.table.rowCount()):
            if self.table.cellWidget(row, 5) is button:
                command = self.commands()[row]
                self.send_requested.emit(command.content, command.hex_mode, command.line_ending)
                return
