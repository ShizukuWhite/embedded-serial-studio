"""Graphical editor for safe automatic response rules."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from embedded_serial_studio.encoding import EncodingManager
from embedded_serial_studio.response import AutoResponseRule, MatchType, ResponseType


class AutoResponseWidget(QWidget):
    rules_changed = Signal()
    reset_counts_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.enable_engine = QCheckBox("Enable Auto Response")
        self.enable_engine.setToolTip("Globally enable or disable all automatic response rules.")
        self.maximum_rate = QSpinBox(); self.maximum_rate.setRange(1, 1000); self.maximum_rate.setValue(20); self.maximum_rate.setMinimumWidth(92)
        self.maximum_rate.setAlignment(Qt.AlignRight); self.maximum_rate.setAccelerated(True)
        self.loop_window = QSpinBox(); self.loop_window.setRange(0, 60_000); self.loop_window.setValue(1500); self.loop_window.setMinimumWidth(104)
        self.loop_window.setAlignment(Qt.AlignRight); self.loop_window.setAccelerated(True)
        add = QPushButton("Add Rule"); remove = QPushButton("Remove Selected"); validate = QPushButton("Validate Rules"); reset = QPushButton("Reset Counts")
        validate.setProperty("accent", True)
        self.status = QLabel("Disabled")
        self.status.setObjectName("responseStatus"); self.status.setProperty("running", False)

        engine_card = QFrame(); engine_card.setObjectName("panel")
        engine_bar = QGridLayout(engine_card); engine_bar.setContentsMargins(12, 9, 12, 9); engine_bar.setHorizontalSpacing(9); engine_bar.setVerticalSpacing(7)
        engine_bar.addWidget(QLabel("Response engine"), 0, 0); engine_bar.addWidget(self.enable_engine, 0, 1); engine_bar.addWidget(self.status, 0, 2)
        engine_bar.setColumnStretch(3, 1)
        engine_bar.addWidget(QLabel("Rate limit"), 1, 0); engine_bar.addWidget(self.maximum_rate, 1, 1); engine_bar.addWidget(QLabel("requests/s"), 1, 2)
        engine_bar.addWidget(QLabel("Echo guard"), 1, 4); engine_bar.addWidget(self.loop_window, 1, 5); engine_bar.addWidget(QLabel("ms"), 1, 6)

        self.framing = QComboBox()
        for mode in ("Raw","CR","LF","CRLF","Fixed","Markers","Idle"):
            self.framing.addItem(mode, mode)
        self.framing.setProperty("i18n_items", True)
        self.frame_size = QSpinBox()
        self.frame_size.setRange(1,65536)
        self.frame_size.setValue(8)
        self.gap = QSpinBox()
        self.gap.setRange(1,60000)
        self.gap.setValue(30)
        self.head = QLineEdit("AA 55")
        self.tail = QLineEdit("0D 0A")
        engine_bar.addWidget(QLabel("Framing"),2,0)
        engine_bar.addWidget(self.framing,2,1,1,2)
        self.options = [(self.frame_size,"Bytes","Fixed"), (self.gap,"ms","Idle"),
                        (self.head,"Header (HEX)","Markers"), (self.tail,"Tail (HEX)","Markers")]
        self.controls = []
        for widget, name, mode in self.options:
            label = QLabel(name)
            col = 4 if widget != self.tail else 6
            engine_bar.addWidget(label,2,col)
            engine_bar.addWidget(widget,2,col+1)
            self.controls.append((widget,label,mode))
            (widget.textChanged if isinstance(widget,QLineEdit) else widget.valueChanged).connect(lambda *_: self.rules_changed.emit())
        self.framing.currentIndexChanged.connect(self._mode_changed)
        self._mode_changed()
        actions = QGridLayout(); actions.setHorizontalSpacing(8); actions.setVerticalSpacing(6)
        actions.addWidget(QLabel("Rules"), 0, 0); actions.setColumnStretch(1, 1)
        actions.addWidget(add, 0, 2); actions.addWidget(remove, 0, 3)
        actions.addWidget(reset, 1, 2); actions.addWidget(validate, 1, 3)
        self.table = QTableWidget(0, 11)
        self.table.setHorizontalHeaderLabels(["ON", "Name", "Type", "Match", "Response", "Format", "Delay", "Encoding", "Cooldown", "Count", "Status"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows); self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False); self.table.verticalHeader().setVisible(False); self.table.verticalHeader().setDefaultSectionSize(36)
        header = self.table.horizontalHeader(); header.setMinimumSectionSize(54)
        header.setSectionResizeMode(QHeaderView.Interactive); header.setSectionResizeMode(3, QHeaderView.Stretch); header.setSectionResizeMode(4, QHeaderView.Stretch)
        for column, width in {0: 54, 1: 130, 2: 115, 5: 96, 6: 94, 7: 105, 8: 94, 9: 70, 10: 105}.items():
            self.table.setColumnWidth(column, width)
        layout = QVBoxLayout(self); layout.setContentsMargins(12, 12, 12, 12); layout.setSpacing(10)
        layout.addWidget(engine_card); layout.addLayout(actions); layout.addWidget(self.table)
        add.clicked.connect(self.add_rule); remove.clicked.connect(self.remove_selected)
        validate.clicked.connect(self.rules_changed); reset.clicked.connect(self.reset_counts_requested)
        self.enable_engine.toggled.connect(self._enabled_changed)
        self.maximum_rate.valueChanged.connect(self.rules_changed); self.loop_window.valueChanged.connect(self.rules_changed)
        self.table.itemChanged.connect(self.rules_changed)

    def _mode_changed(self):
        for widget,label,mode in self.controls:
            widget.setVisible(self.framing.currentData()==mode)
            label.setVisible(self.framing.currentData()==mode)
        self.rules_changed.emit()

    def framing_config(self):
        return dict(mode=self.framing.currentData(), size=self.frame_size.value(),
                    gap=self.gap.value(), head=self.head.text(), tail=self.tail.text())

    def restore_framing(self, config):
        self.framing.setCurrentIndex(max(0,self.framing.findData(config.get("mode","Raw"))))
        for widget,key,default in [(self.frame_size,"size",8),(self.gap,"gap",30)]:
            value = config.get(key,default)
            widget.setValue(value if type(value) is int and 1<=value<=65536 else default)
        self.head.setText(str(config.get("head","AA 55")))
        self.tail.setText(str(config.get("tail","0D 0A")))

    def add_rule(self, rule: AutoResponseRule | bool = False) -> None:
        if not isinstance(rule, AutoResponseRule):
            rule = AutoResponseRule()
        blocked = self.table.blockSignals(True)
        row = self.table.rowCount(); self.table.insertRow(row)
        enabled = QCheckBox(); enabled.setChecked(rule.enabled); self.table.setCellWidget(row, 0, enabled)
        self.table.setItem(row, 1, QTableWidgetItem(rule.name))
        match_type = QComboBox(); match_type.addItems([item.value for item in MatchType]); match_type.setCurrentText(rule.match_type); self.table.setCellWidget(row, 2, match_type)
        self.table.setItem(row, 3, QTableWidgetItem(rule.match_pattern)); self.table.setItem(row, 4, QTableWidgetItem(rule.response))
        response_type = QComboBox(); response_type.addItems([item.value for item in ResponseType]); response_type.setCurrentText(rule.response_type); self.table.setCellWidget(row, 5, response_type)
        delay = QSpinBox(); delay.setRange(0, 3_600_000); delay.setValue(rule.delay_ms); delay.setSuffix(" ms"); self.table.setCellWidget(row, 6, delay)
        encoding = QComboBox(); encoding.addItems(EncodingManager.ENCODINGS); encoding.setCurrentText(rule.encoding); self.table.setCellWidget(row, 7, encoding)
        cooldown = QSpinBox(); cooldown.setRange(0, 60_000); cooldown.setValue(rule.cooldown_ms); cooldown.setSuffix(" ms"); self.table.setCellWidget(row, 8, cooldown)
        count = QTableWidgetItem(str(rule.trigger_count)); count.setFlags(count.flags() & ~Qt.ItemIsEditable); self.table.setItem(row, 9, count)
        self.table.setItem(row, 10, QTableWidgetItem(""))
        translator = getattr(self.window(), "translator", None)
        if translator:
            for widget in (enabled, match_type, response_type, delay, encoding, cooldown): translator.apply(widget)
        for widget in (enabled, match_type, response_type, delay, encoding, cooldown):
            signal = getattr(widget, "toggled", None) or getattr(widget, "currentTextChanged", None) or getattr(widget, "valueChanged", None)
            signal.connect(self.rules_changed)
        self.table.blockSignals(blocked)
        self.rules_changed.emit()

    def rules(self) -> list[AutoResponseRule]:
        result = []
        for row in range(self.table.rowCount()):
            result.append(AutoResponseRule(
                enabled=self.table.cellWidget(row, 0).isChecked(),
                name=self._text(row, 1) or f"Rule {row + 1}",
                match_type=self.table.cellWidget(row, 2).currentText(),
                match_pattern=self._text(row, 3), response=self._text(row, 4),
                response_type=self.table.cellWidget(row, 5).currentText(),
                delay_ms=self.table.cellWidget(row, 6).value(),
                encoding=self.table.cellWidget(row, 7).currentText(),
                cooldown_ms=self.table.cellWidget(row, 8).value(),
                trigger_count=int(self._text(row, 9) or 0),
            ))
        return result

    def set_rules(self, rules: list[AutoResponseRule]) -> None:
        blocked = self.blockSignals(True)
        self.table.setRowCount(0)
        for rule in rules:
            self.add_rule(rule)
        self.blockSignals(blocked)
        self.rules_changed.emit()

    def set_rule_status(self, row: int, status: str, valid: bool = True) -> None:
        if 0 <= row < self.table.rowCount():
            blocked = self.table.blockSignals(True)
            item = self.table.item(row, 10) or QTableWidgetItem(); item.setText(status)
            item.setForeground(QColor("#a6da95" if valid else "#ed8796"))
            self.table.setItem(row, 10, item)
            self.table.blockSignals(blocked)

    def update_counts(self, rules: list[AutoResponseRule]) -> None:
        blocked = self.table.blockSignals(True)
        for row, rule in enumerate(rules):
            if row < self.table.rowCount(): self.table.item(row, 9).setText(str(rule.trigger_count))
        self.table.blockSignals(blocked)

    def remove_selected(self) -> None:
        for row in sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(row)
        self.rules_changed.emit()

    def _enabled_changed(self, enabled: bool) -> None:
        source = "Running" if enabled else "Disabled"
        translator = getattr(self.window(), "translator", None)
        self.status.setText(translator.text(source) if translator else source)
        self.status.setProperty("running", enabled)
        self.status.style().unpolish(self.status); self.status.style().polish(self.status)
        self.rules_changed.emit()

    def _text(self, row: int, column: int) -> str:
        item = self.table.item(row, column)
        return item.text() if item else ""
