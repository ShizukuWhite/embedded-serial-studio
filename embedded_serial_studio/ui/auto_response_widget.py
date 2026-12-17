"""Graphical editor for safe automatic response rules."""

from __future__ import annotations

from . import theme
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from dataclasses import replace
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
        self.status = QLabel("Disabled")
        self.status.setObjectName("responseStatus"); self.status.setProperty("running", False)

        engine_card = QFrame(); engine_card.setObjectName("panel")
        engine_bar = QGridLayout(engine_card); engine_bar.setContentsMargins(12, 9, 12, 9); engine_bar.setHorizontalSpacing(9); engine_bar.setVerticalSpacing(7)
        engine_bar.addWidget(QLabel("Response engine"), 0, 0); engine_bar.addWidget(self.enable_engine, 0, 1); engine_bar.addWidget(self.status, 0, 2)
        engine_bar.setColumnMinimumWidth(3, 18)
        engine_bar.setColumnStretch(8, 1)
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
        actions = QHBoxLayout()
        actions.addWidget(QLabel("Rules"))
        actions.addStretch()
        for button in (reset, validate, remove, add):
            actions.addWidget(button)
        add.setProperty("accent", True)
        self.entries = []
        self.loading = False
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["ON", "Name", "Match", "Response", "Count", "Status"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(38)
        header = self.table.horizontalHeader()
        header.setMinimumSectionSize(34)
        header.setSectionResizeMode(QHeaderView.Stretch)
        for col, width in ((0, 58), (4, 70), (5, 120)):
            header.setSectionResizeMode(col, QHeaderView.Fixed)
            self.table.setColumnWidth(col, width)
        self.table.setMinimumHeight(116)
        self.table.setWordWrap(False)
        self.empty = QLabel("Add a rule to set the incoming pattern and reply.", self.table.viewport())
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setAttribute(Qt.WA_TransparentForMouseEvents)
        empty_layout = QVBoxLayout(self.table.viewport())
        empty_layout.addWidget(self.empty)
        self.table.setStyleSheet("QTableWidget::indicator { width:17px; height:17px; }")
        self.editor = QFrame()
        self.editor.setObjectName("panel")
        form = QGridLayout(self.editor)
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(7)
        self.name = QLineEdit()
        self.pattern = QLineEdit()
        self.reply = QLineEdit()
        self.match_type = QComboBox()
        self.response_type = QComboBox()
        self.encoding = QComboBox()
        for combo, choices in ((self.match_type, MatchType), (self.response_type, ResponseType)):
            combo.setProperty("i18n_items", True)
            for choice in choices:
                combo.addItem(choice.value, choice.value)
        self.encoding.addItems(EncodingManager.ENCODINGS)
        self.delay = QSpinBox()
        self.cooldown = QSpinBox()
        self.delay.setRange(0, 3600000)
        self.cooldown.setRange(0, 60000)
        for spin in (self.delay, self.cooldown):
            spin.setSuffix(" ms")
            spin.valueChanged.connect(self._edit)
        for combo in (self.match_type, self.response_type, self.encoding):
            combo.currentIndexChanged.connect(self._edit)
        for field in (self.name, self.pattern, self.reply):
            field.setMaxLength(1048576)
            field.editingFinished.connect(self._edit)
        self.form = form
        self.labels = [QLabel(key) for key in ("Name", "Encoding", "Match", "Delay", "Response", "Cooldown")]
        form.addWidget(self.labels[0], 0, 0)
        form.addWidget(self.name, 0, 1, 1, 3)
        form.addWidget(self.labels[1], 0, 4)
        form.addWidget(self.encoding, 0, 5)
        for i, (kind, field, spin) in enumerate([
            (self.match_type, self.pattern, self.delay),
            (self.response_type, self.reply, self.cooldown)
        ], 1):
            form.addWidget(self.labels[2*i], i, 0)
            form.addWidget(kind, i, 1)
            form.addWidget(field, i, 2, 1, 2)
            form.addWidget(self.labels[2*i+1], i, 4)
            form.addWidget(spin, i, 5)
        form.setColumnStretch(2, 1)
        self.editor.hide()
        layout = QVBoxLayout(self)
        layout.addWidget(engine_card)
        layout.addLayout(actions)
        self.compact = [(form.itemAt(i).widget(), form.getItemPosition(i)) for i in range(form.count())]
        self.body = QVBoxLayout()
        self.body.addWidget(self.table, 1)
        self.body.addWidget(self.editor)
        layout.addLayout(self.body, 1)
        self.wide = False
        self.table.currentCellChanged.connect(self._select)
        self.table.itemChanged.connect(self._toggle)
        add.clicked.connect(self.add_rule); remove.clicked.connect(self.remove_selected)
        validate.clicked.connect(self.rules_changed); reset.clicked.connect(self.reset_counts_requested)
        self.enable_engine.toggled.connect(self._enabled_changed)
        self.maximum_rate.valueChanged.connect(self.rules_changed); self.loop_window.valueChanged.connect(self.rules_changed)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        wide = self.width() >= 1190 and self.height() >= 560
        if wide == self.wide:
            return
        self.wide = wide
        form = self.form
        while form.count():
            form.takeAt(0)
        self.body.setDirection(QVBoxLayout.LeftToRight if wide else QVBoxLayout.TopToBottom)
        form.setColumnStretch(2, 0 if wide else 1)
        form.setColumnStretch(1, 1 if wide else 0)
        self.editor.setMaximumWidth(420 if wide else 16777215)
        self.editor.setMinimumWidth(370 if wide else 0)
        if wide:
            for row, (index, widget) in enumerate([(0, self.name), (2, self.match_type),
                    (4, self.response_type), (1, self.encoding), (3, self.delay), (5, self.cooldown)]):
                line = (0, 1, 3, 5, 6, 7)[row]
                form.addWidget(self.labels[index], line, 0)
                form.addWidget(widget, line, 1)
            form.addWidget(self.pattern, 2, 0, 1, 2)
            form.addWidget(self.reply, 4, 0, 1, 2)
            form.setRowStretch(8, 1)
        else:
            form.setRowStretch(8, 0)
            for widget, pos in self.compact:
                form.addWidget(widget, *pos)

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

    def _select(self, row, *_):
        self.editor.setVisible(row >= 0)
        if row < 0:
            return
        rule = self.entries[row]
        self.loading = True
        try:
            self.name.setText(rule.name)
            self.pattern.setText(rule.match_pattern)
            self.reply.setText(rule.response)
            self.match_type.setCurrentIndex(max(0, self.match_type.findData(rule.match_type)))
            self.response_type.setCurrentIndex(max(0, self.response_type.findData(rule.response_type)))
            self.encoding.setCurrentText(rule.encoding)
            self.delay.setValue(rule.delay_ms)
            self.cooldown.setValue(rule.cooldown_ms)
        finally:
            self.loading = False

    def _toggle(self, item):
        if item.column() == 0:
            self.entries[item.row()].enabled = item.checkState() == Qt.Checked
            self.rules_changed.emit()

    def _edit(self):
        row = self.table.currentRow()
        if self.loading or row < 0:
            return
        rule = self.entries[row]
        rule.name = self.name.text()
        rule.match_type = self.match_type.currentData()
        rule.match_pattern = self.pattern.text()
        rule.response_type = self.response_type.currentData()
        rule.response = self.reply.text()
        rule.encoding = self.encoding.currentText()
        rule.delay_ms = self.delay.value()
        rule.cooldown_ms = self.cooldown.value()
        self._preview(row)
        self.rules_changed.emit()

    def _preview(self, row):
        rule = self.entries[row]
        for column, value in enumerate((rule.name, rule.match_pattern, rule.response), 1):
            item = self.table.item(row, column)
            item.setText(value)
            item.setToolTip(value)

    def add_rule(self, rule: AutoResponseRule | bool = False) -> None:
        new = not isinstance(rule, AutoResponseRule)
        rule = AutoResponseRule() if new else replace(rule)
        if new:
            translator = getattr(self.window(), "translator", None)
            if translator:
                rule.name = translator.text("New Rule")
        row = len(self.entries)
        self.entries.append(rule)
        self.empty.hide()
        blocked = self.table.blockSignals(True)
        self.table.insertRow(row)
        for col in range(6):
            self.table.setItem(row, col, QTableWidgetItem())
        self.table.item(row, 0).setCheckState(Qt.Checked if rule.enabled else Qt.Unchecked)
        self.table.item(row, 4).setText(str(rule.trigger_count))
        self.table.item(row, 4).setTextAlignment(Qt.AlignCenter)
        self._preview(row)
        self.table.blockSignals(blocked)
        self.table.setCurrentCell(row, 1)
        self.table.scrollToItem(self.table.item(row, 1))
        if new:
            self.name.setFocus()
            self.name.selectAll()
        self.rules_changed.emit()

    def rules(self) -> list[AutoResponseRule]:
        return [replace(rule, name=rule.name or f"Rule {i + 1}") for i, rule in enumerate(self.entries)]

    def set_rules(self, rules: list[AutoResponseRule]) -> None:
        blocked = self.blockSignals(True)
        self.table.setRowCount(0)
        self.entries.clear()
        self.empty.setVisible(not rules)
        for rule in rules:
            self.add_rule(rule)
        if rules:
            self.table.setCurrentCell(0, 1)
        self.blockSignals(blocked)
        self.rules_changed.emit()

    def set_rule_status(self, row: int, status: str, valid: bool = True) -> None:
        if 0 <= row < len(self.entries):
            item = self.table.item(row, 5)
            item.setData(Qt.UserRole, status)
            translator = getattr(self.window(), "translator", None)
            item.setText(translator.text(status) if translator else status)
            item.setToolTip(item.text())
            theme.foreground(item, "green" if valid else "red")

    def update_counts(self, rules: list[AutoResponseRule]) -> None:
        for row, (rule, entry) in enumerate(zip(rules, self.entries)):
            entry.trigger_count = rule.trigger_count
            self.table.item(row, 4).setText(str(rule.trigger_count))

    def remove_selected(self) -> None:
        rows = sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True)
        if not rows:
            return
        blocked = self.table.blockSignals(True)
        for row in rows:
            self.table.removeRow(row)
            self.entries.pop(row)
        if self.entries:
            self.table.selectRow(min(rows[-1], len(self.entries) - 1))
        self.table.blockSignals(blocked)
        self.empty.setVisible(not self.entries)
        self._select(self.table.currentRow())
        self.rules_changed.emit()

    def _enabled_changed(self, enabled: bool) -> None:
        source = "Running" if enabled else "Disabled"
        translator = getattr(self.window(), "translator", None)
        self.status.setText(translator.text(source) if translator else source)
        self.status.setProperty("running", enabled)
        self.status.style().unpolish(self.status); self.status.style().polish(self.status)
        self.rules_changed.emit()
