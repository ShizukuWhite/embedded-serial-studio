"""Serial port configuration dock contents."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Signal
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QVBoxLayout, QWidget, QSizePolicy,
)

from embedded_serial_studio.serial_comm import SerialConfig
from embedded_serial_studio.serial_comm.serial_manager import PortInfo


class SerialPanel(QWidget):
    open_requested = Signal(object)
    close_requested = Signal()
    refresh_requested = Signal()
    clear_counters_requested = Signal()
    auto_reconnect_changed = Signal(bool)

    BAUD_RATES = (1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200,
                  230400, 460800, 921600, 1000000, 2000000)

    def __init__(self) -> None:
        super().__init__()
        self.port_combo = QComboBox()
        self._preferred_port = ""
        self.port_combo.currentIndexChanged.connect(self._remember_port_selection)
        self.port_combo.setPlaceholderText("No ports detected")
        self.refresh_button = QPushButton("Refresh")
        self.baud_combo = QComboBox()
        self.baud_combo.setEditable(True)
        self.baud_combo.addItems([str(value) for value in self.BAUD_RATES])
        self.baud_combo.setCurrentText("115200")
        self.baud_combo.lineEdit().setValidator(QIntValidator(1, 10_000_000, self))
        self.data_combo = QComboBox(); self.data_combo.addItems(["5", "6", "7", "8"]); self.data_combo.setCurrentText("8")
        self.stop_combo = QComboBox(); self.stop_combo.addItems(["1", "1.5", "2"])
        self.parity_combo = QComboBox()
        for option in ("None", "Odd", "Even", "Mark", "Space"):
            self.parity_combo.addItem(option, option)
        self.parity_combo.setProperty("i18n_items", True)
        self.flow_combo = QComboBox()
        for option in ("None", "RTS/CTS", "XON/XOFF"):
            self.flow_combo.addItem(option, option)
        self.flow_combo.setProperty("i18n_items", True)
        self.open_button = QPushButton("Open Port")
        self.open_button.setProperty("accent", True)
        self._connected = False
        self._reconnecting = False
        self.clear_button = QPushButton("Clear Counters")
        self.auto_reconnect = QCheckBox("Auto Reconnect")
        self.state_label = QLabel("Disconnected")
        self.rx_label = QLabel("RX: 0 B / 0 packets")
        self.tx_label = QLabel("TX: 0 B / 0 packets")

        for combo in (self.port_combo, self.flow_combo, self.baud_combo, self.parity_combo):
            combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.port_combo.setMinimumContentsLength(5)
        self.port_combo.currentTextChanged.connect(self.port_combo.setToolTip)
        self.port_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.state_label.setObjectName("portStatus")
        self.state_label.setWordWrap(True)
        self.rx_label.setWordWrap(True)
        self.tx_label.setWordWrap(True)
        port_row = QWidget(); row = QHBoxLayout(port_row); row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.port_combo, 1); row.addWidget(self.refresh_button)
        form = QFormLayout()
        form.setContentsMargins(4, 6, 4, 6)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.addRow(port_row)
        form.addRow("Baud rate", self.baud_combo)
        form.addRow("Data bits", self.data_combo); form.addRow("Stop bits", self.stop_combo)
        form.addRow("Parity", self.parity_combo); form.addRow("Flow control", self.flow_combo)
        group = QGroupBox("Serial Configuration"); group.setLayout(form)
        layout = QVBoxLayout(self); layout.setContentsMargins(6,5,6,5); layout.addWidget(self.state_label); layout.addWidget(group); layout.addWidget(self.auto_reconnect); layout.addWidget(self.open_button)
        layout.addSpacing(8); layout.addWidget(self.rx_label); layout.addWidget(self.tx_label)
        layout.addWidget(self.clear_button); layout.addStretch()
        self.refresh_button.clicked.connect(self.refresh_requested)
        self.clear_button.clicked.connect(self.clear_counters_requested)
        self.open_button.clicked.connect(self._toggle)
        self.auto_reconnect.toggled.connect(self.auto_reconnect_changed)

    def set_ports(self, ports: list[PortInfo], selected: str = "") -> None:
        current = str(selected or self.port_combo.currentData() or self._preferred_port or "")
        if current:
            self._preferred_port = current
        blocked = self.port_combo.blockSignals(True)
        try:
            self.port_combo.clear()
            for port in ports:
                self.port_combo.addItem(port.label, port.device)
            index = self.port_combo.findData(current) if current else -1
            if index >= 0:
                self.port_combo.setCurrentIndex(index)
            elif current or not self.port_combo.count():
                self.port_combo.setCurrentIndex(-1)
            else:
                self.port_combo.setCurrentIndex(0)
        finally:
            self.port_combo.blockSignals(blocked)
        self.retranslate()

    def _remember_port_selection(self, _index: int) -> None:
        selected = self.port_combo.currentData()
        if selected:
            self._preferred_port = str(selected)

    @property
    def preferred_port(self) -> str:
        return str(self.port_combo.currentData() or self._preferred_port or "")

    def retranslate(self) -> None:
        translator = getattr(self.window(), "translator", None)
        source = "No ports detected" if not self.port_combo.count() else "Select an available port"
        self.port_combo.setPlaceholderText(translator.text(source) if translator else source)

    def config(self) -> SerialConfig:
        port = self.port_combo.currentData() or ""
        return SerialConfig(
            port=str(port), baudrate=int(self.baud_combo.currentText()),
            data_bits=int(self.data_combo.currentText()), stop_bits=float(self.stop_combo.currentText()),
            parity=str(self.parity_combo.currentData() or self.parity_combo.currentText()),
            flow_control=str(self.flow_combo.currentData() or self.flow_combo.currentText()),
        )

    def stored_config(self) -> SerialConfig:
        return replace(self.config(), port=self.preferred_port)

    def apply_config(self, config: SerialConfig) -> None:
        self.baud_combo.setCurrentText(str(config.baudrate)); self.data_combo.setCurrentText(str(config.data_bits))
        self.stop_combo.setCurrentText(f"{config.stop_bits:g}")
        parity_index = self.parity_combo.findData(config.parity)
        if parity_index >= 0:
            self.parity_combo.setCurrentIndex(parity_index)
        flow_index = self.flow_combo.findData(config.flow_control)
        if flow_index >= 0:
            self.flow_combo.setCurrentIndex(flow_index)
        self._preferred_port = config.port
        index = self.port_combo.findData(config.port)
        self.port_combo.setCurrentIndex(index)
        self.retranslate()

    def set_connected(self, connected: bool) -> None:
        self._connected = bool(connected)
        self._reconnecting = False
        translator = getattr(self.window(), "translator", None)
        label = "Close Port" if self._connected else "Open Port"
        self.open_button.setText(translator.text(label) if translator else label)
        if not connected:
            self.state_label.setText("Disconnected")
        for widget in (self.port_combo, self.baud_combo, self.data_combo, self.stop_combo,
                       self.parity_combo, self.flow_combo, self.refresh_button):
            widget.setEnabled(not connected)
        self.open_button.setEnabled(True)

    def set_reconnecting(self, reconnecting: bool) -> None:
        self._reconnecting = bool(reconnecting) and not self._connected
        enabled = not self._connected
        for widget in (self.port_combo, self.baud_combo, self.data_combo, self.stop_combo,
                       self.parity_combo, self.flow_combo, self.refresh_button):
            widget.setEnabled(enabled)
        self.open_button.setEnabled(True)

    def set_status(self, text: str) -> None:
        self.state_label.setText(text)

    def set_counters(self, rx_bytes: int, tx_bytes: int, rx_packets: int, tx_packets: int) -> None:
        translator = getattr(self.window(), "translator", None)
        translate = translator.text if translator else lambda text, **values: text.format(**values)
        self.rx_label.setText(translate("RX: {bytes:,} B / {packets:,} packets", bytes=rx_bytes, packets=rx_packets))
        self.tx_label.setText(translate("TX: {bytes:,} B / {packets:,} packets", bytes=tx_bytes, packets=tx_packets))

    def _toggle(self) -> None:
        if self._connected:
            self.close_requested.emit()
        else:
            try:
                self.open_requested.emit(self.config())
            except ValueError as exc:
                self.open_requested.emit(exc)
