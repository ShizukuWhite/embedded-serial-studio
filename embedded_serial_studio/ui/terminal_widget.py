"""Buffered communication view with multiple byte representations."""

from __future__ import annotations

from collections import OrderedDict, deque
from dataclasses import dataclass
from datetime import datetime
import re
from time import perf_counter

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QFontDialog, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
    QPlainTextDocumentLayout, QSpinBox, QVBoxLayout, QWidget,
)

from embedded_serial_studio.encoding import EncodingManager
from embedded_serial_studio.models import MessageDirection, SerialMessage
from .smart_auto_scroll import SmartAutoScroll


class SendEdit(QPlainTextEdit):
    send_shortcut = Signal()
    history_previous = Signal()
    history_next = Signal()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and event.modifiers() & Qt.ControlModifier:
            self.send_shortcut.emit(); event.accept(); return
        if event.key() == Qt.Key_Up and not event.modifiers():
            self.history_previous.emit(); event.accept(); return
        if event.key() == Qt.Key_Down and not event.modifiers():
            self.history_next.emit(); event.accept(); return
        super().keyPressEvent(event)


@dataclass(slots=True)
class _RenderRun:
    text: str
    direction: MessageDirection
    highlighted: bool = False
    port: str = ""
    offset: int = 0
    end_message: bool = False
    append_block: bool = False


class SearchDialog(QDialog):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent); self.setWindowTitle("Find")
        self.query = QLineEdit(); self.case = QCheckBox("Case sensitive"); self.regex = QCheckBox("Regex")
        buttons = QDialogButtonBox(QDialogButtonBox.Close); self.next_button = buttons.addButton("Find Next", QDialogButtonBox.ActionRole)
        form = QFormLayout(self); form.addRow("Find", self.query); form.addRow(self.case); form.addRow(self.regex); form.addRow(buttons)
        buttons.rejected.connect(self.close)


class TerminalWidget(QWidget):
    send_requested = Signal(str, bool, str)
    clear_requested = Signal()
    monitor_cleared = Signal()
    display_overflow = Signal(int, int)
    source_history_evicted = Signal()

    MODES = ("Text", "HEX", "HEX + ASCII", "Decimal", "Binary")
    ALL_PORTS = "__all_ports__"
    MAX_HISTORY_BLOCKS = 50_000
    MAX_HISTORY_CHARS = 2_000_000
    MAX_SOURCE_DOCUMENTS = 8
    MAX_QUEUE_MESSAGES = 20_000
    MAX_QUEUE_BYTES = 8 * 1024 * 1024
    MAX_FRAME_MESSAGES = 250
    MAX_FRAME_RAW_BYTES = 64 * 1024
    MAX_FRAME_CHARS = 96 * 1024
    MAX_FRAME_TIME_MS = 8.0
    MAX_COALESCE_RAW_BYTES = 2 * 1024
    MAX_RENDER_CHARS_PER_FRAME = 16 * 1024
    MAX_RENDER_INSERT_CHARS = 2 * 1024
    MAX_RENDER_BLOCK_CHARS = 2 * 1024

    def __init__(self) -> None:
        super().__init__()
        self.display_mode = QComboBox(); self.display_mode.addItems(self.MODES)
        self.rx_encoding = QComboBox(); self.rx_encoding.addItems(EncodingManager.ENCODINGS)
        self.tx_encoding = QComboBox(); self.tx_encoding.addItems(EncodingManager.ENCODINGS)
        self.error_policy = QComboBox(); self.error_policy.addItems(EncodingManager.ERROR_POLICIES); self.error_policy.setCurrentText("replace")
        self.input_source_combo = QComboBox()
        self.timestamp_check = QCheckBox("Timestamp"); self.timestamp_check.setChecked(True)
        self.auto_scroll_check = QCheckBox("Auto Scroll"); self.auto_scroll_check.setChecked(True)
        self.pause_check = QCheckBox("Pause Display")
        self.filter_edit = QLineEdit(); self.filter_edit.setPlaceholderText("Include filter")
        self.hide_edit = QLineEdit(); self.hide_edit.setPlaceholderText("Hide filter")
        self.highlight_edit = QLineEdit("ERROR,WARNING,FAIL,OK"); self.highlight_edit.setPlaceholderText("Highlight words")
        self.clear_button = QPushButton("Clear Monitor")
        self.clear_button.setToolTip(
            "Clear visible monitor content and queued monitor display data; saved file logs are preserved."
        )
        toolbar = QGridLayout(); toolbar.setHorizontalSpacing(8); toolbar.setVerticalSpacing(4)
        toolbar.addWidget(QLabel("View"), 0, 0); toolbar.addWidget(self.display_mode, 0, 1)
        toolbar.addWidget(QLabel("RX"), 0, 2); toolbar.addWidget(self.rx_encoding, 0, 3)
        toolbar.addWidget(QLabel("TX"), 1, 0); toolbar.addWidget(self.tx_encoding, 1, 1)
        toolbar.addWidget(QLabel("Errors"), 1, 2); toolbar.addWidget(self.error_policy, 1, 3)
        self.font_button = QPushButton("Monitor font…")
        self.font_button.clicked.connect(self.choose_font)
        toolbar.addWidget(self.font_button, 1, 5)
        toolbar.addWidget(QLabel("Receive from"), 0, 4); toolbar.addWidget(self.input_source_combo, 0, 5)
        toolbar.addWidget(self.timestamp_check, 2, 0); toolbar.addWidget(self.auto_scroll_check, 2, 1)
        toolbar.addWidget(self.pause_check, 2, 2); toolbar.setColumnStretch(4, 1); toolbar.addWidget(self.clear_button, 2, 5)
        filterbar = QHBoxLayout(); filterbar.addWidget(self.filter_edit); filterbar.addWidget(self.hide_edit); filterbar.addWidget(self.highlight_edit)
        self.output = QPlainTextEdit(); self.output.setReadOnly(True)
        self.apply_font("")
        self.output.document().setMaximumBlockCount(self.MAX_HISTORY_BLOCKS)
        self._max_history_chars = self.MAX_HISTORY_CHARS
        self.input = SendEdit(); self.input.setMaximumHeight(100); self.input.setPlaceholderText("Enter text or hexadecimal bytes…")
        self.send_target_combo = QComboBox()
        self.hex_check = QCheckBox("HEX Send")
        self.hex_hint = QLabel("")
        self.ending_combo = QComboBox(); self.ending_combo.addItems(["No Ending", "CR", "LF", "CRLF"]); self.ending_combo.setCurrentText("CRLF")
        self.send_button = QPushButton("Send  Ctrl+Enter")
        self.timed_check = QCheckBox("Timed Send")
        self.interval_spin = QSpinBox(); self.interval_spin.setRange(10, 3_600_000); self.interval_spin.setValue(1000); self.interval_spin.setSuffix(" ms")
        sendbar = QHBoxLayout(); sendbar.addWidget(self.hex_check); sendbar.addWidget(self.hex_hint)
        sendbar.addWidget(QLabel("Send to")); sendbar.addWidget(self.send_target_combo); sendbar.addWidget(self.ending_combo)
        sendbar.addWidget(self.timed_check); sendbar.addWidget(self.interval_spin); sendbar.addStretch(); sendbar.addWidget(self.send_button)
        layout = QVBoxLayout(self); layout.addLayout(toolbar); layout.addLayout(filterbar); layout.addWidget(self.output, 1); layout.addWidget(self.input); layout.addLayout(sendbar)
        self._queue: deque[SerialMessage] = deque()
        self._render_queue: deque[_RenderRun] = deque()
        self._render_queue_chars = 0
        self._render_formats: dict[tuple[MessageDirection, bool], QTextCharFormat] = {}
        self._queued_bytes = 0
        self._max_queue_bytes = self.MAX_QUEUE_BYTES
        self._max_queue_messages = self.MAX_QUEUE_MESSAGES
        self._max_frame_messages = self.MAX_FRAME_MESSAGES
        self._max_frame_raw_bytes = self.MAX_FRAME_RAW_BYTES
        self._max_frame_chars = self.MAX_FRAME_CHARS
        self._max_frame_time_ms = self.MAX_FRAME_TIME_MS
        self._dropped_display_messages = 0
        self._dropped_display_bytes = 0
        self._display_active = True
        self._offset = 0
        self._highlight_pattern: re.Pattern[str] | None = None
        self._timer = QTimer(self); self._timer.setInterval(16); self._timer.timeout.connect(self.flush)
        self._timer.start()
        self._send_timer = QTimer(self); self._send_timer.timeout.connect(self._send)
        self.clear_button.clicked.connect(self.clear)
        self.send_button.clicked.connect(self._send); self.input.send_shortcut.connect(self._send)
        self.timed_check.toggled.connect(self._toggle_timed_send); self.interval_spin.valueChanged.connect(self._send_timer.setInterval)
        self.hex_check.toggled.connect(self._hex_mode_changed)
        self.highlight_edit.textChanged.connect(self._rebuild_highlight_pattern)
        self._rebuild_highlight_pattern()
        self._scroll_follower = SmartAutoScroll(self.output, self.auto_scroll_check)
        initial_document = self.output.document()
        initial_document.setParent(self)
        self._display_source = self.ALL_PORTS
        self._source_documents = OrderedDict([(self.ALL_PORTS, initial_document)])
        self._source_offsets = {self.ALL_PORTS: 0}
        self._search_dialog: SearchDialog | None = None

    def apply_font(self, saved):
        font = QFont()
        if not isinstance(saved, str) or not saved or not font.fromString(saved) or not 6 <= font.pointSizeF() <= 72:
            font = QFont("Consolas", 12)
        self.monitor_font = font.toString()
        self.output.setStyleSheet(f"font-size: {font.pointSizeF():g}pt")
        self.output.setFont(font)
        self.output.document().setDefaultFont(font)
        for document in getattr(self, "_source_documents", {}).values():
            document.setDefaultFont(font)

    def choose_font(self):
        accepted, font = QFontDialog.getFont(self.output.font(), self)
        if accepted:
            self.apply_font(font.toString())

    def enqueue(self, message: SerialMessage) -> None:
        self.enqueue_many([message])

    def set_port_choices(self, choices: list[tuple[str, int]]) -> None:
        selected = self.send_target_combo.currentData()
        self.send_target_combo.blockSignals(True)
        self.send_target_combo.clear()
        for label, slot in choices:
            self.send_target_combo.addItem(label, slot)
        index = self.send_target_combo.findData(selected)
        self.send_target_combo.setCurrentIndex(index if index >= 0 else (0 if choices else -1))
        self.send_target_combo.setEnabled(bool(choices))
        self.send_target_combo.blockSignals(False)
        selected = self.input_source_combo.currentData()
        self.input_source_combo.blockSignals(True)
        self.input_source_combo.clear()
        translator = getattr(self.window(), "translator", None)
        self.input_source_combo.addItem(translator.text("All ports") if translator else "All ports", self.ALL_PORTS)
        for label, slot in choices:
            self.input_source_combo.addItem(label, slot)
        index = self.input_source_combo.findData(selected)
        self.input_source_combo.setCurrentIndex(index if index >= 0 else 0)
        self.input_source_combo.setEnabled(bool(choices))
        self.input_source_combo.blockSignals(False)

    def enqueue_many(self, messages: list[SerialMessage]) -> None:
        dropped_messages = dropped_bytes = 0
        for message in messages:
            weight = self._message_weight(message)
            if weight > self._max_queue_bytes:
                dropped_messages += 1; dropped_bytes += weight
                continue
            while self._queue and (
                len(self._queue) >= self._max_queue_messages
                or self._queued_bytes + weight > self._max_queue_bytes
            ):
                oldest = self._queue.popleft()
                oldest_weight = self._message_weight(oldest)
                self._queued_bytes -= oldest_weight
                dropped_messages += 1; dropped_bytes += oldest_weight
            self._queue.append(message); self._queued_bytes += weight
        if dropped_messages:
            self._dropped_display_messages += dropped_messages
            self._dropped_display_bytes += dropped_bytes
            self.display_overflow.emit(dropped_messages, dropped_bytes)

    @staticmethod
    def _message_weight(message: SerialMessage) -> int:
        # Account for the raw payload and a conservative UTF-8-sized decoded
        # copy; the message-count limit separately bounds Python object cost.
        return len(message.raw_data) + 4 * len(message.decoded_text or "")

    def set_display_active(self, active: bool) -> None:
        self._display_active = bool(active)
        if self._display_active:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()

    def _rebuild_highlight_pattern(self) -> None:
        words = sorted(
            (word.strip() for word in self.highlight_edit.text().split(",") if word.strip()),
            key=len,
            reverse=True,
        )
        self._highlight_pattern = (
            re.compile("|".join(re.escape(word) for word in words), re.IGNORECASE)
            if words else None
        )

    def flush(self) -> None:
        if not self._display_active or self.pause_check.isChecked() or not (self._queue or self._render_queue):
            return
        started = perf_counter()
        if not self._render_queue:
            pending: list[SerialMessage] = []
            pending_raw_bytes = pending_chars = 0
            while self._queue and len(pending) < self._max_frame_messages:
                message = self._queue[0]
                raw_bytes = len(message.raw_data)
                estimated_chars = self._estimate_render_chars(message)
                if pending and (
                    pending_raw_bytes + raw_bytes > self._max_frame_raw_bytes
                    or pending_chars + estimated_chars > self._max_frame_chars
                    or (perf_counter() - started) * 1000 >= self._max_frame_time_ms
                ):
                    break
                message = self._queue.popleft()
                self._queued_bytes -= self._message_weight(message)
                pending.append(message)
                pending_raw_bytes += raw_bytes
                pending_chars += estimated_chars

            include_filter, hide_filter = self.filter_edit.text(), self.hide_edit.text()
            if include_filter or hide_filter:
                # Filter the complete coalesced record before splitting its
                # rendered form. A keyword spanning an output slice must still
                # match exactly as it did before render work became incremental.
                display_messages = pending
            else:
                display_messages = [
                    part
                    for message in pending
                    for part in self._split_large_display_message(message)
                ]
            batch = self._coalesce(display_messages, max_raw_bytes=self.MAX_COALESCE_RAW_BYTES)
            for index, message in enumerate(batch):
                formatted = self._format(message)
                if self._visible(formatted):
                    self._queue_formatted(formatted, message.direction, message.port)
                if index and (perf_counter() - started) * 1000 >= self._max_frame_time_ms:
                    remainder = batch[index + 1:]
                    for item in reversed(remainder):
                        self._queue.appendleft(item)
                        self._queued_bytes += self._message_weight(item)
                    break

        cursor = self.output.textCursor(); cursor.movePosition(QTextCursor.End)
        cursor.beginEditBlock()
        try:
            rendered = self._drain_render_queue(cursor, started)
        finally:
            cursor.endEditBlock()
        self._trim_history()
        if rendered and self.auto_scroll_check.isChecked():
            self._scroll_follower.follow(cursor)

    def _queue_formatted(self, text: str, direction: MessageDirection, port: str = "") -> None:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        runs: list[tuple[str, bool]] = []
        position = 0
        if self._highlight_pattern is not None:
            for match in self._highlight_pattern.finditer(text):
                if match.start() > position:
                    runs.append((text[position:match.start()], False))
                runs.append((match.group(), True))
                position = match.end()
        if position < len(text):
            runs.append((text[position:], False))
        if not runs and text:
            runs.append((text, False))
        if not runs:
            return
        render_runs: list[_RenderRun] = []
        block_chars = 0
        for run_text, highlighted in runs:
            offset = 0
            while offset < len(run_text):
                if block_chars >= self.MAX_RENDER_BLOCK_CHARS:
                    if run_text[offset] == "\n":
                        render_runs.append(_RenderRun("\n", direction, highlighted, port))
                        offset += 1
                        block_chars = 0
                    else:
                        render_runs[-1].append_block = True
                        block_chars = 0
                    continue

                capacity = self.MAX_RENDER_BLOCK_CHARS - block_chars
                newline = run_text.find("\n", offset)
                if newline >= 0 and newline - offset < capacity:
                    segment = run_text[offset:newline + 1]
                    render_runs.append(_RenderRun(segment, direction, highlighted, port))
                    offset = newline + 1
                    block_chars = 0
                    continue

                available = len(run_text) - offset
                take = min(available, capacity)
                segment = run_text[offset:offset + take]
                render_runs.append(_RenderRun(segment, direction, highlighted, port))
                offset += take
                block_chars += take

        if not render_runs:
            return
        render_runs[-1].end_message = True
        render_runs[-1].append_block = render_runs[-1].append_block or not text.endswith("\n")
        self._render_queue.extend(render_runs)
        self._render_queue_chars += sum(len(run.text) for run in render_runs)

    def _render_format(self, direction: MessageDirection, highlighted: bool) -> QTextCharFormat:
        key = (direction, highlighted)
        char_format = self._render_formats.get(key)
        if char_format is None:
            color = {
                MessageDirection.RX: "#8bd5ca", MessageDirection.TX: "#8aadf4",
                MessageDirection.SYSTEM: "#f5a97f", MessageDirection.ERROR: "#ed8796",
            }[direction]
            char_format = QTextCharFormat()
            char_format.setForeground(QColor("#181926" if highlighted else color))
            if highlighted:
                char_format.setBackground(QColor("#eed49f"))
                char_format.setFontWeight(QFont.Weight.Bold)
            self._render_formats[key] = char_format
        return char_format

    def _drain_render_queue(self, cursor: QTextCursor, started: float) -> bool:
        remaining = self.MAX_RENDER_CHARS_PER_FRAME
        rendered = 0
        while self._render_queue and remaining > 0:
            run = self._render_queue[0]
            available = len(run.text) - run.offset
            take = min(available, remaining, self.MAX_RENDER_INSERT_CHARS)
            if take:
                cursor.insertText(
                    run.text[run.offset:run.offset + take],
                    self._render_format(run.direction, run.highlighted),
                )
                run.offset += take
                self._render_queue_chars -= take
                remaining -= take
                rendered += take
            if run.offset >= len(run.text):
                self._render_queue.popleft()
                if run.append_block:
                    cursor.insertBlock()
            if rendered and (perf_counter() - started) * 1000 >= self._max_frame_time_ms:
                break
        return rendered > 0

    def _estimate_render_chars(self, message: SerialMessage) -> int:
        size = len(message.raw_data)
        mode = self.display_mode.currentText()
        multiplier = {"Text": 4, "HEX": 3, "HEX + ASCII": 4,
                      "Decimal": 4, "Binary": 9}.get(mode, 4)
        return multiplier * size + 96

    def _insert_formatted(self, cursor: QTextCursor, text: str, direction: MessageDirection) -> None:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        color = {MessageDirection.RX: "#8bd5ca", MessageDirection.TX: "#8aadf4",
                 MessageDirection.SYSTEM: "#f5a97f", MessageDirection.ERROR: "#ed8796"}[direction]
        base_format = QTextCharFormat(); base_format.setForeground(QColor(color))
        pattern = self._highlight_pattern
        position = 0
        if pattern is not None:
            for match in pattern.finditer(text):
                if match.start() > position:
                    cursor.insertText(text[position:match.start()], base_format)
                highlight_format = QTextCharFormat(base_format)
                highlight_format.setBackground(QColor("#eed49f"))
                highlight_format.setForeground(QColor("#181926"))
                highlight_format.setFontWeight(QFont.Weight.Bold)
                cursor.insertText(match.group(), highlight_format)
                position = match.end()
        if position < len(text):
            cursor.insertText(text[position:], base_format)
        if not text.endswith("\n"):
            cursor.insertBlock()

    def _trim_history(self) -> None:
        document = self.output.document()
        excess = document.characterCount() - 1 - self._max_history_chars
        if excess <= 0:
            return
        block = document.findBlock(excess)
        next_block = block.next()
        trim_end = next_block.position() if next_block.isValid() and next_block.next().isValid() else excess
        cursor = QTextCursor(document)
        cursor.setPosition(0); cursor.setPosition(trim_end, QTextCursor.KeepAnchor)
        cursor.removeSelectedText()

    def discard_pending(self) -> bool:
        had_pending = bool(self._queue or self._render_queue)
        self._queue.clear(); self._queued_bytes = 0
        self._render_queue.clear(); self._render_queue_chars = 0
        self._dropped_display_messages = 0; self._dropped_display_bytes = 0
        return had_pending

    def switch_display_source(self, source: object) -> None:
        if source == self._display_source:
            return
        # Deliver undrained records to logging and other views, then drop only
        # this view's pending render work before changing documents.
        self.clear_requested.emit()
        self.discard_pending()
        self._source_offsets[self._display_source] = self._offset
        document = self._source_documents.get(source)
        if document is None:
            document = QTextDocument(self)
            document.setDocumentLayout(QPlainTextDocumentLayout(document))
            document.setDefaultFont(self.output.font())
            document.setMaximumBlockCount(self.MAX_HISTORY_BLOCKS)
            self._source_documents[source] = document
        self._source_documents.move_to_end(source)
        self.output.setDocument(document)
        self._display_source = source
        self._offset = self._source_offsets.get(source, 0)
        if self.auto_scroll_check.isChecked():
            self._scroll_follower.follow()
        while len(self._source_documents) > self.MAX_SOURCE_DOCUMENTS:
            old_source, old_document = self._source_documents.popitem(last=False)
            self._source_offsets.pop(old_source, None)
            if not old_document.isEmpty():
                self.source_history_evicted.emit()
            old_document.deleteLater()

    def forget_source(self, source: object) -> None:
        if source == self._display_source:
            self.switch_display_source(self.ALL_PORTS)
        document = self._source_documents.pop(source, None)
        self._source_offsets.pop(source, None)
        if document is not None:
            document.deleteLater()

    def discard_pending_for_port(self, port: str) -> bool:
        if not port:
            return False
        kept_messages = [message for message in self._queue if message.port != port]
        kept_runs = [run for run in self._render_queue if run.port != port]
        changed = len(kept_messages) != len(self._queue) or len(kept_runs) != len(self._render_queue)
        if changed:
            self._queue = deque(kept_messages)
            self._queued_bytes = sum(self._message_weight(message) for message in kept_messages)
            self._render_queue = deque(kept_runs)
            self._render_queue_chars = sum(len(run.text) - run.offset for run in kept_runs)
        return changed

    def clear(self) -> None:
        # The owner persists the not-yet-batched records to the file logger and
        # other views, but must not enqueue them back into this display queue.
        self.clear_requested.emit()
        self.discard_pending()
        self.output.clear(); self._offset = 0
        self.monitor_cleared.emit()

    def _send(self) -> None:
        self.send_requested.emit(self.input.toPlainText(), self.hex_check.isChecked(), self.ending_combo.currentText())

    def _hex_mode_changed(self, enabled: bool) -> None:
        self.ending_combo.setEnabled(not enabled)
        if enabled:
            self.display_mode.setCurrentText("HEX")
        source = "Raw HEX bytes; line ending ignored" if enabled else ""
        translator = getattr(self.window(), "translator", None)
        self.hex_hint.setText(translator.text(source) if translator and source else source)

    def stop_timed_send(self) -> None:
        self.timed_check.setChecked(False)

    def _toggle_timed_send(self, enabled: bool) -> None:
        if enabled:
            self._send_timer.start(self.interval_spin.value())
        else:
            self._send_timer.stop()

    def show_find(self) -> None:
        if self._search_dialog is None:
            self._search_dialog = SearchDialog(self)
            self._search_dialog.next_button.clicked.connect(self._find_next)
            self._search_dialog.query.returnPressed.connect(self._find_next)
        translator = getattr(self.window(), "translator", None)
        if translator: translator.apply(self._search_dialog)
        self._search_dialog.show(); self._search_dialog.raise_(); self._search_dialog.query.setFocus()

    def _find_next(self) -> None:
        if self._search_dialog is None or not self._search_dialog.query.text(): return
        flags = QTextDocument.FindCaseSensitively if self._search_dialog.case.isChecked() else QTextDocument.FindFlags()
        query = self._search_dialog.query.text()
        if self._search_dialog.regex.isChecked():
            from PySide6.QtCore import QRegularExpression
            found = self.output.find(QRegularExpression(query), flags)
        else: found = self.output.find(query, flags)
        if not found:
            cursor = self.output.textCursor(); cursor.movePosition(QTextCursor.Start); self.output.setTextCursor(cursor)
            self.output.find(query, flags)

    def _visible(self, text: str) -> bool:
        include, hidden = self.filter_edit.text(), self.hide_edit.text()
        return (not include or include.casefold() in text.casefold()) and (not hidden or hidden.casefold() not in text.casefold())

    def _highlight(self, escaped: str) -> str:
        import re
        words = [word.strip() for word in self.highlight_edit.text().split(",") if word.strip()]
        for word in sorted(words, key=len, reverse=True):
            escaped = re.sub(re.escape(html.escape(word)), lambda match: f'<span style="background:#eed49f;color:#181926;font-weight:700">{match.group(0)}</span>', escaped, flags=re.IGNORECASE)
        return escaped

    def _format(self, message: SerialMessage) -> str:
        prefix = ""
        if self.timestamp_check.isChecked():
            prefix += "[" + message.timestamp.strftime("%H:%M:%S.%f")[:-3] + "] "
        if message.port:
            prefix += f"[{message.port}] "
        prefix += f"{message.direction.value} "
        data = message.raw_data
        mode = self.display_mode.currentText()
        if mode == "Text":
            body = self._safe_text(message)
        elif mode == "HEX": body = data.hex(" ").upper()
        elif mode == "Decimal": body = " ".join(str(value) for value in data)
        elif mode == "Binary": body = " ".join(f"{value:08b}" for value in data)
        else:
            hex_part = " ".join(f"{value:02X}" for value in data)
            ascii_part = "".join(chr(value) if 32 <= value < 127 else "." for value in data)
            body = f"{self._offset:08X}  {hex_part:<48}  {ascii_part}"
            self._offset += len(data)
        return prefix + body

    @staticmethod
    def _safe_text(message: SerialMessage) -> str:
        text = message.decoded_text if message.decoded_text is not None else message.raw_data.decode("utf-8", "replace")
        has_invalid = "\ufffd" in text
        has_binary_control = any(value < 32 and value not in (9, 10, 13) for value in message.raw_data)
        if not has_invalid and not has_binary_control:
            return text
        return "".join(chr(value) if 32 <= value < 127 else f"\\x{value:02X}" for value in message.raw_data)

    @staticmethod
    def _coalesce(
        messages: list[SerialMessage], window_ms: int = 50,
        max_raw_bytes: int = 2 * 1024,
    ) -> list[SerialMessage]:
        """Join adjacent OS read chunks without changing byte counters or storage."""
        result: list[SerialMessage] = []
        group: list[SerialMessage] = []
        group_raw_bytes = 0

        def flush_group() -> None:
            nonlocal group_raw_bytes
            if not group:
                return
            first, last = group[0], group[-1]
            raw = b"".join(message.raw_data for message in group)
            decoded = (
                "".join(message.decoded_text or "" for message in group)
                if all(message.decoded_text is not None for message in group) else None
            )
            result.append(SerialMessage(last.timestamp, first.direction, raw, first.port, decoded))
            group.clear()
            group_raw_bytes = 0

        for message in messages:
            message_size = max(len(message.raw_data), len(message.decoded_text or ""))
            if group:
                previous = group[-1]
                elapsed_ms = (message.timestamp - previous.timestamp).total_seconds() * 1000
                can_join = (
                    message.direction == previous.direction
                    and message.port == previous.port
                    and message.direction in (MessageDirection.RX, MessageDirection.TX)
                    and 0 <= elapsed_ms <= window_ms
                    and group_raw_bytes + message_size <= max_raw_bytes
                )
                if not can_join:
                    flush_group()
            group.append(message)
            group_raw_bytes += message_size
        flush_group()
        return result

    def _split_large_display_message(self, message: SerialMessage) -> list[SerialMessage]:
        """Keep a single large OS read from becoming one expensive text block."""
        limit = self.MAX_COALESCE_RAW_BYTES
        raw = message.raw_data
        if max(len(raw), len(message.decoded_text or "")) <= limit:
            return [message]

        # Preserve whole-message filter semantics. Filtering is less common;
        # avoid splitting when active because a match can span a chunk boundary.
        if self.filter_edit.text() or self.hide_edit.text():
            return [message]

        mode = self.display_mode.currentText()
        if mode == "Text":
            text = message.decoded_text
            if text is None:
                text = raw.decode("utf-8", "replace")
            has_invalid = "\ufffd" in text
            has_binary_control = any(value < 32 and value not in (9, 10, 13) for value in raw)
            if not has_invalid and not has_binary_control:
                return [
                    SerialMessage(message.timestamp, message.direction, b"", message.port, text[offset:offset + limit])
                    for offset in range(0, len(text), limit)
                ]

        return [
            SerialMessage(message.timestamp, message.direction, raw[offset:offset + limit], message.port, None)
            for offset in range(0, len(raw), limit)
        ]
