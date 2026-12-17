"""Visual custom binary frame protocol editor."""

from __future__ import annotations

from . import theme
from PySide6.QtCore import Signal
from PySide6.QtGui import QColor
from .table_editors import fit_editors
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from embedded_serial_studio.protocol import BinaryField, BinaryProtocolConfig
from embedded_serial_studio.protocol.binary_config import TYPE_FORMATS


class ProtocolDesignerWidget(QWidget):
    configuration_changed = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.header_edit = QLineEdit("AA 55")
        self.endian = QComboBox(); self.endian.addItems(["Little", "Big"])
        self.length_type = QComboBox(); self.length_type.addItems(["None", "uint8", "uint16"])
        self.length_includes = QComboBox(); self.length_includes.addItems(["Payload", "Payload + Checksum", "Whole Frame"])
        self.checksum = QComboBox(); self.checksum.addItems(["None", "Sum8", "XOR8", "CRC16-MODBUS", "CRC16-CCITT"])
        self.checksum_scope = QComboBox(); self.checksum_scope.addItems(["Payload", "Length + Payload", "Header + Length + Payload"]); self.checksum_scope.setCurrentText("Header + Length + Payload")
        self.max_payload = QSpinBox(); self.max_payload.setRange(1, 1_000_000); self.max_payload.setValue(4096)
        form = QFormLayout(); form.addRow("Header (HEX)", self.header_edit); form.addRow("Byte order", self.endian)
        form.addRow("Length field", self.length_type); form.addRow("Length includes", self.length_includes)
        form.addRow("Checksum", self.checksum); form.addRow("Checksum scope", self.checksum_scope); form.addRow("Maximum payload", self.max_payload)
        frame_box = QGroupBox("Frame"); frame_box.setLayout(form)
        self.fields = QTableWidget(0, 5); self.fields.setHorizontalHeaderLabels(["Name", "Type", "Scale", "Offset", "Labels (0=Off,1=On)"]); self.fields.setColumnWidth(4,170)
        fit_editors(self.fields)
        self.fields.horizontalHeader().setMinimumSectionSize(100)
        for column, width in ((1, 125), (2, 158), (3, 158)):
            self.fields.setColumnWidth(column, width)
        self.fields.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        add = QPushButton("Add Field"); remove = QPushButton("Remove Selected"); apply = QPushButton("Validate & Apply")
        bar = QHBoxLayout(); bar.addWidget(add); bar.addWidget(remove); bar.addStretch(); bar.addWidget(apply)
        self.status = QLabel("Not applied")
        self.runtime_status = QLabel("Frames 0  CRC errors 0  Malformed 0  Discarded 0 B")
        layout = QVBoxLayout(self); layout.addWidget(frame_box); layout.addLayout(bar); layout.addWidget(self.fields); layout.addWidget(self.status); layout.addWidget(self.runtime_status)
        add.clicked.connect(self.add_field); remove.clicked.connect(self.remove_selected); apply.clicked.connect(self.validate_and_apply)
        self.set_config(BinaryProtocolConfig())

    def add_field(self, field: BinaryField | bool = False) -> None:
        if not isinstance(field, BinaryField): field = BinaryField(name=f"CH{self.fields.rowCount() + 1}")
        row = self.fields.rowCount(); self.fields.insertRow(row); self.fields.setItem(row, 0, QTableWidgetItem(field.name))
        kind = QComboBox(); kind.addItems(TYPE_FORMATS); kind.setCurrentText(field.data_type); self.fields.setCellWidget(row, 1, kind)
        scale = QDoubleSpinBox(); scale.setRange(-1e12, 1e12); scale.setDecimals(9); scale.setValue(field.scale); self.fields.setCellWidget(row, 2, scale)
        offset = QDoubleSpinBox(); offset.setRange(-1e12, 1e12); offset.setDecimals(9); offset.setValue(field.offset); self.fields.setCellWidget(row, 3, offset)
        self.fields.setItem(row, 4, QTableWidgetItem(field.labels))

    def config(self) -> BinaryProtocolConfig:
        fields = []
        for row in range(self.fields.rowCount()):
            name = self.fields.item(row, 0).text() if self.fields.item(row, 0) else ""
            fields.append(BinaryField(name, self.fields.cellWidget(row, 1).currentText(), self.fields.cellWidget(row, 2).value(), self.fields.cellWidget(row, 3).value(), self.fields.item(row,4).text() if self.fields.item(row,4) else ""))
        return BinaryProtocolConfig(self.header_edit.text(), self.endian.currentText(), fields, self.length_type.currentText(), self.length_includes.currentText(), self.checksum.currentText(), self.checksum_scope.currentText(), self.max_payload.value())

    def set_config(self, config: BinaryProtocolConfig) -> None:
        self.header_edit.setText(config.header); self.endian.setCurrentText(config.endian); self.length_type.setCurrentText(config.length_type)
        self.length_includes.setCurrentText(config.length_includes); self.checksum.setCurrentText(config.checksum)
        self.checksum_scope.setCurrentText(config.checksum_scope); self.max_payload.setValue(config.max_payload_bytes)
        self.fields.setRowCount(0)
        for field in config.fields: self.add_field(field)

    def validate_and_apply(self) -> bool:
        try:
            config = self.config(); config.validate()
            translator = getattr(self.window(), "translator", None); source = "Valid — payload {size} bytes"
            self.status.setText(translator.text(source, size=config.payload_size) if translator else source.format(size=config.payload_size)); theme.local(self.status, "color:@green")
            self.configuration_changed.emit(config); return True
        except ValueError as exc:
            self.status.setText(str(exc)); theme.local(self.status, "color:@red"); return False

    def remove_selected(self) -> None:
        for row in sorted({index.row() for index in self.fields.selectedIndexes()}, reverse=True): self.fields.removeRow(row)

    def set_runtime_counters(self, frames: int, crc_errors: int, malformed: int, discarded: int) -> None:
        translator = getattr(self.window(), "translator", None); source = "Frames {frames}  CRC errors {crc}  Malformed {malformed}  Discarded {discarded} B"
        self.runtime_status.setText(translator.text(source, frames=frames, crc=crc_errors, malformed=malformed, discarded=discarded) if translator else source.format(frames=frames, crc=crc_errors, malformed=malformed, discarded=discarded))
