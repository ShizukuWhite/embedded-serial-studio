"""ANSI-aware serial terminal with direct key transmission."""

from __future__ import annotations

from collections import deque
from time import perf_counter

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontDatabase, QKeyEvent, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QHBoxLayout, QLabel, QPushButton, QTextEdit, QVBoxLayout, QWidget

from embedded_serial_studio.terminal import AnsiParser, AnsiToken
from .smart_auto_scroll import SmartAutoScroll


ANSI_COLORS = {
    30: "#494d64", 31: "#ed8796", 32: "#a6da95", 33: "#eed49f",
    34: "#8aadf4", 35: "#c6a0f6", 36: "#8bd5ca", 37: "#cad3f5",
    90: "#5b6078", 91: "#ee99a0", 92: "#b7bdf8", 93: "#f5a97f",
    94: "#91d7e3", 95: "#f5bde6", 96: "#7dc4e4", 97: "#f4dbd6",
}


LIGHT_ANSI = dict(zip(ANSI_COLORS.values(), (
    "#364353", "#b72841", "#007353", "#865011", "#1849ac", "#6d429f", "#006e75", "#203344",
    "#556b7e", "#c02a57", "#317339", "#a95110", "#145ca0", "#943972", "#09657e", "#213854"
)))


class TerminalScreen(QTextEdit):
    key_bytes = Signal(bytes)
    MAX_HISTORY_BLOCKS = 50_000
    MAX_HISTORY_CHARS = 2_000_000
    MAX_LINE_CHARS = 8_192

    def __init__(self) -> None:
        super().__init__()
        self.setReadOnly(True); self.setUndoRedoEnabled(False)
        self.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.document().setMaximumBlockCount(self.MAX_HISTORY_BLOCKS)
        self._max_history_chars = self.MAX_HISTORY_CHARS
        self.enter_bytes = b"\r\n"

    def trim_history(self, active_cursor: QTextCursor | None = None) -> int:
        document = self.document()
        original_count = document.characterCount()

        # QTextEdit lays out a whole paragraph as one unit. A continuous UART
        # stream without LF can therefore turn into a multi-megabyte block,
        # even though the document has a total-history limit. Keep the active
        # terminal line bounded so layout cost cannot grow with run time.
        if active_cursor is not None and active_cursor.document() is document:
            block = active_cursor.block()
            line_excess = len(block.text()) - self.MAX_LINE_CHARS
            if line_excess > 0:
                line_start = block.position()
                cursor_position = active_cursor.position()
                trim_cursor = QTextCursor(document)
                cursor_column = cursor_position - line_start
                if cursor_column <= line_excess:
                    # A CR or cursor-left sequence may update the start of a
                    # long line. Keep that fresh text and discard its tail.
                    trim_start = line_start + self.MAX_LINE_CHARS
                    trim_cursor.setPosition(trim_start)
                    trim_cursor.setPosition(block.position() + len(block.text()), QTextCursor.KeepAnchor)
                    adjusted_cursor_position = min(cursor_position, trim_start)
                else:
                    trim_cursor.setPosition(line_start)
                    trim_cursor.setPosition(line_start + line_excess, QTextCursor.KeepAnchor)
                    adjusted_cursor_position = cursor_position - line_excess
                trim_cursor.removeSelectedText()
                active_cursor.setPosition(max(0, adjusted_cursor_position))

        excess = document.characterCount() - 1 - self._max_history_chars
        if excess > 0:
            block = document.findBlock(excess)
            next_block = block.next()
            trim_end = next_block.position() if next_block.isValid() and next_block.next().isValid() else excess
            cursor_position = active_cursor.position() if active_cursor is not None else None
            trim_cursor = QTextCursor(document)
            trim_cursor.setPosition(0); trim_cursor.setPosition(trim_end, QTextCursor.KeepAnchor)
            trim_cursor.removeSelectedText()
            if active_cursor is not None and cursor_position is not None:
                active_cursor.setPosition(max(0, cursor_position - trim_end))

        return original_count - document.characterCount()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        modifiers = event.modifiers()
        key = event.key()
        if modifiers & Qt.ControlModifier and key == Qt.Key_C:
            if modifiers & Qt.ShiftModifier:
                payload = b"\x03"
            elif self.textCursor().hasSelection():
                self.copy(); event.accept(); return
            else:
                payload = b"\x03"
        elif modifiers & Qt.ControlModifier and key == Qt.Key_V:
            payload = QApplication.clipboard().text().encode("utf-8")
            if payload:
                self.key_bytes.emit(payload)
            event.accept(); return
        elif modifiers & Qt.ControlModifier and key == Qt.Key_Z: payload = b"\x1a"
        elif key in (Qt.Key_Return, Qt.Key_Enter): payload = self.enter_bytes
        elif key == Qt.Key_Backspace: payload = b"\x08"
        elif key == Qt.Key_Up: payload = b"\x1b[A"
        elif key == Qt.Key_Down: payload = b"\x1b[B"
        elif key == Qt.Key_Right: payload = b"\x1b[C"
        elif key == Qt.Key_Left: payload = b"\x1b[D"
        elif event.text() and not (modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)):
            payload = event.text().encode("utf-8")
        else:
            super().keyPressEvent(event); return
        self.key_bytes.emit(payload); event.accept()


class TerminalEmulatorWidget(QWidget):
    raw_send_requested = Signal(bytes)
    display_overflow = Signal(int)
    history_trimmed = Signal(int)
    MAX_PENDING_CHARS = 1_000_000
    MAX_CHARS_PER_FRAME = 4_096
    MAX_CHARS_PER_SLICE = 512
    MAX_FRAME_TIME_MS = 4.0
    HISTORY_TRIM_NOTICE_MS = 1_000

    def __init__(self) -> None:
        super().__init__()
        self.light_screen = False
        self.screen = TerminalScreen()
        self.input_source_combo = QComboBox()
        self.local_echo = QComboBox(); self.local_echo.addItems(["Off", "On", "Auto"])
        self.enter_mode = QComboBox(); self.enter_mode.addItems(["CR", "LF", "CRLF"]); self.enter_mode.setCurrentText("CRLF")
        self.ansi_check = QCheckBox("ANSI"); self.ansi_check.setChecked(True)
        self.auto_scroll_check = QCheckBox("Auto Scroll"); self.auto_scroll_check.setChecked(True)
        clear = QPushButton("Clear")
        bar = QHBoxLayout(); bar.addWidget(QLabel("Input")); bar.addWidget(self.input_source_combo)
        bar.addWidget(self.ansi_check); bar.addWidget(self.auto_scroll_check); bar.addWidget(self.local_echo); bar.addWidget(self.enter_mode); bar.addStretch(); bar.addWidget(clear)
        layout = QVBoxLayout(self); layout.addLayout(bar); layout.addWidget(self.screen)
        self._parser = AnsiParser()
        self._output_cursor = QTextCursor(self.screen.document()); self._output_cursor.movePosition(QTextCursor.End)
        self._scroll_follower = SmartAutoScroll(self.screen, self.auto_scroll_check)
        self._auto_echo_pending = ""
        self._pending_text: deque[str] = deque()
        self._pending_chars = 0
        self._max_pending_chars = self.MAX_PENDING_CHARS
        self._max_chars_per_frame = self.MAX_CHARS_PER_FRAME
        self._max_chars_per_slice = self.MAX_CHARS_PER_SLICE
        self._max_frame_time_ms = self.MAX_FRAME_TIME_MS
        self._display_active = True
        self._resync_pending = False
        self._pending_carriage_return = False
        self._trimmed_chars_pending_notice = 0
        self._format_key = ("#cad3f5", 400)
        self._format_cache: dict[tuple[str, int], QTextCharFormat] = {}
        self._line_text: list[str] = []
        self._line_formats: list[tuple[str, int]] = []
        self._rendered_line_text: list[str] = []
        self._rendered_line_formats: list[tuple[str, int]] = []
        self._line_column = 0
        self._load_line_model()
        self._render_timer = QTimer(self); self._render_timer.setSingleShot(True)
        self._render_timer.timeout.connect(self._drain_pending_text)
        self._trim_notice_timer = QTimer(self); self._trim_notice_timer.setSingleShot(True)
        self._trim_notice_timer.setInterval(self.HISTORY_TRIM_NOTICE_MS)
        self._trim_notice_timer.timeout.connect(self._emit_history_trim_notice)
        self.screen.key_bytes.connect(self._key_bytes); self.enter_mode.currentTextChanged.connect(self._set_ending)
        clear.clicked.connect(self.clear); self._set_ending("CRLF")

    def set_input_sources(self, choices: list[tuple[str, int]]) -> None:
        selected = self.input_source_combo.currentData()
        self.input_source_combo.blockSignals(True)
        self.input_source_combo.clear()
        for label, slot in choices:
            self.input_source_combo.addItem(label, slot)
        index = self.input_source_combo.findData(selected)
        self.input_source_combo.setCurrentIndex(index if index >= 0 else (0 if choices else -1))
        self.input_source_combo.setEnabled(bool(choices))
        self.input_source_combo.blockSignals(False)

    def set_display_active(self, active: bool) -> None:
        self._display_active = bool(active)
        if not self._display_active:
            self._render_timer.stop()
        elif self._pending_text and not self._render_timer.isActive():
            self._render_timer.start(0)

    def enqueue_text(self, text: str) -> None:
        if not text:
            return
        dropped = 0
        if len(text) > self._max_pending_chars:
            dropped = self._pending_chars + len(text) - self._max_pending_chars
            self._pending_text.clear(); self._pending_chars = 0
            text = text[-self._max_pending_chars:]
            self._resync_pending = True
        else:
            excess = self._pending_chars + len(text) - self._max_pending_chars
            while excess > 0 and self._pending_text:
                oldest = self._pending_text.popleft()
                if len(oldest) <= excess:
                    removed = len(oldest); excess -= removed
                else:
                    removed = excess
                    self._pending_text.appendleft(oldest[removed:])
                    excess = 0
                self._pending_chars -= removed
                dropped += removed
            if dropped:
                self._resync_pending = True
        self._pending_text.append(text); self._pending_chars += len(text)
        if dropped:
            self.display_overflow.emit(dropped)
        if self._display_active and not self._render_timer.isActive():
            self._render_timer.start(0)

    def _drain_pending_text(self) -> None:
        if not self._display_active or not self._pending_text:
            return
        if self._resync_pending:
            self._parser.reset()
            self._pending_carriage_return = False
            self.screen.clear()
            self._output_cursor = QTextCursor(self.screen.document())
            self._output_cursor.movePosition(QTextCursor.End)
            self._format_key = ("#cad3f5", 400)
            self._load_line_model()
            self._resync_pending = False

        started = perf_counter()
        remaining = self._max_chars_per_frame
        changed = False
        edit_block_cursor = self._output_cursor
        edit_block_cursor.beginEditBlock()
        try:
            while self._pending_text and remaining > 0:
                chunk = self._pending_text[0]
                take = min(len(chunk), remaining, self._max_chars_per_slice)
                piece = chunk[:take]
                if take == len(chunk):
                    self._pending_text.popleft()
                else:
                    self._pending_text[0] = chunk[take:]
                self._pending_chars -= take
                remaining -= take
                changed = self._consume_text(piece) or changed
                if self._max_chars_per_frame - remaining and (
                    (perf_counter() - started) * 1000 >= self._max_frame_time_ms
                ):
                    break
        finally:
            edit_block_cursor.endEditBlock()
        if changed:
            self._finish_render_batch()
        if self._pending_text:
            # A zero-delay continuation yields to Qt between bounded work
            # slices without imposing Windows' coarse 16 ms timer cadence.
            self._render_timer.start(0)

    def feed(self, text: str) -> None:
        if not text:
            return
        edit_block_cursor = self._output_cursor
        edit_block_cursor.beginEditBlock()
        try:
            changed = self._consume_text(text)
        finally:
            edit_block_cursor.endEditBlock()
        if changed:
            self._finish_render_batch()

    def _consume_text(self, text: str) -> bool:
        if self.local_echo.currentText() == "Auto" and self._auto_echo_pending:
            common = 0
            for expected, actual in zip(self._auto_echo_pending, text):
                if expected != actual: break
                common += 1
            if common:
                self._auto_echo_pending = self._auto_echo_pending[common:]
                text = text[common:]
            elif text:
                self._auto_echo_pending = ""
        if not text:
            return False
        if not self.ansi_check.isChecked():
            self._insert_plain_terminal_text(text)
        else:
            for token in self._parser.feed(text):
                if self._pending_carriage_return:
                    if token.kind == "text" and token.value.startswith("\n"):
                        # CRLF terminates the displayed row; it should not
                        # split that row at column zero and move its contents
                        # below the newline.
                        self._line_column = len(self._line_text)
                    self._pending_carriage_return = False
                self._apply(token)
                self._pending_carriage_return = token.kind == "carriage_return"
        return True

    def _finish_render_batch(self) -> None:
        self._commit_line_model()
        trimmed = self.screen.trim_history(self._output_cursor)
        if trimmed:
            self._trimmed_chars_pending_notice += trimmed
            self._load_line_model()
        if self._trimmed_chars_pending_notice and not self._trim_notice_timer.isActive():
            self._trim_notice_timer.start()
        if self.auto_scroll_check.isChecked():
            self._scroll_follower.follow()

    def _emit_history_trim_notice(self) -> None:
        trimmed = self._trimmed_chars_pending_notice
        self._trimmed_chars_pending_notice = 0
        if trimmed:
            self.history_trimmed.emit(trimmed)

    def discard_pending(self) -> bool:
        had_pending = bool(self._pending_text)
        self._render_timer.stop(); self._pending_text.clear(); self._pending_chars = 0
        self._parser.reset()
        self._resync_pending = False
        self._pending_carriage_return = False
        self._auto_echo_pending = ""
        return had_pending

    def clear(self) -> None:
        self.discard_pending()
        self._trim_notice_timer.stop(); self._trimmed_chars_pending_notice = 0
        self.screen.clear()
        self._output_cursor = QTextCursor(self.screen.document()); self._output_cursor.movePosition(QTextCursor.End)
        self._format_key = ("#cad3f5", 400)
        self._load_line_model()

    def _key_bytes(self, payload: bytes) -> None:
        self.raw_send_requested.emit(payload)
        if self.local_echo.currentText() in ("On", "Auto"):
            echo = payload.decode("utf-8", "replace")
            if self.local_echo.currentText() == "Auto" and not payload.startswith(b"\x1b["):
                self._auto_echo_pending = (self._auto_echo_pending + echo)[-4096:]
            if payload.startswith(b"\x1b["):
                return
            edit_block_cursor = self._output_cursor
            edit_block_cursor.beginEditBlock()
            try:
                if payload == b"\x08": self._apply(AnsiToken("backspace"))
                else: self._insert_plain_terminal_text(echo)
            finally:
                edit_block_cursor.endEditBlock()
            self._finish_render_batch()

    def _set_ending(self, ending: str) -> None:
        self.screen.enter_bytes = {"CR": b"\r", "LF": b"\n", "CRLF": b"\r\n"}[ending]

    def _insert(self, text: str) -> None:
        if not text:
            return
        if "\n" in text:
            # Commit each completed row through the bounded line model too.
            # A single large feed may contain LF, so passing it straight to
            # QTextDocument would bypass the active-row limit and create an
            # expensive, unbounded paragraph before the cursor moves on.
            lines = text.split("\n")
            for index, line in enumerate(lines):
                self._insert_line_text(line)
                if index < len(lines) - 1:
                    self._insert_newline()
            return

        self._insert_line_text(text)

    def _insert_plain_terminal_text(self, text: str) -> None:
        """Insert literal text while retaining basic CR/LF terminal behavior."""
        start = 0
        index = 0
        while index < len(text):
            character = text[index]
            if character not in "\r\n":
                index += 1
                continue
            self._insert_line_text(text[start:index])
            if character == "\r" and index + 1 < len(text) and text[index + 1] == "\n":
                self._insert_newline()
                index += 2
                start = index
            elif character == "\r":
                self._line_column = 0
                index += 1
                start = index
            else:
                self._insert_newline()
                index += 1
                start = index
        self._insert_line_text(text[start:])

    def _insert_newline(self) -> None:
        self._commit_line_model()
        self._output_cursor.insertText("\n", self._format_for_key(self._format_key))
        self._load_line_model()

    def _insert_line_text(self, text: str) -> None:
        if not text:
            return
        column = min(self._line_column, self.screen.MAX_LINE_CHARS)
        if column > len(self._line_text):
            padding = column - len(self._line_text)
            self._line_text.extend(" " * padding)
            self._line_formats.extend([self._format_key] * padding)
        replacement = list(text)
        end = column + len(replacement)
        self._line_text[column:end] = replacement
        self._line_formats[column:end] = [self._format_key] * len(replacement)
        self._line_column = end
        self._cap_line_model()

    def _apply(self, token: AnsiToken) -> None:
        if token.kind == "text": self._insert(token.value); return
        if token.kind == "backspace":
            column = min(self._line_column, len(self._line_text))
            if column > 0:
                del self._line_text[column - 1]
                del self._line_formats[column - 1]
                self._line_column = column - 1
        elif token.kind == "carriage_return":
            self._line_column = 0
        elif token.kind == "csi":
            self._apply_csi(token.value, token.params)

    def _apply_csi(self, command: str, params: tuple[int, ...]) -> None:
        amount = params[0] if params and params[0] else 1
        if command == "m":
            for value in params or (0,):
                color, weight = self._format_key
                if value == 0: self._format_key = ("#cad3f5", 400)
                elif value == 1: self._format_key = (color, 700)
                elif value == 22: self._format_key = (color, 400)
                elif value in ANSI_COLORS: self._format_key = (ANSI_COLORS[value], weight)
                elif value == 39: self._format_key = ("#cad3f5", weight)
        elif command == "J" and (not params or params[0] in (2, 3)):
            self.screen.clear()
            self._output_cursor = QTextCursor(self.screen.document())
            self._output_cursor.movePosition(QTextCursor.End)
            self._load_line_model()
        elif command == "K":
            self._line_text.clear(); self._line_formats.clear(); self._line_column = 0
        elif command in ("H", "f", "A", "B"):
            self._commit_line_model()
            cursor = self._output_cursor
            if command in ("H", "f"):
                cursor.movePosition(QTextCursor.Start)
            elif command == "A":
                cursor.movePosition(QTextCursor.Up, QTextCursor.MoveAnchor, amount)
            else:
                cursor.movePosition(QTextCursor.Down, QTextCursor.MoveAnchor, amount)
            self._output_cursor = cursor
            self._load_line_model()
        elif command == "C":
            self._line_column = min(self.screen.MAX_LINE_CHARS, self._line_column + amount)
        elif command == "D":
            self._line_column = max(0, self._line_column - amount)

    @staticmethod
    def _qt_units(text: str) -> int:
        return len(text.encode("utf-16-le")) // 2

    def refresh_colors(self):
        from . import theme
        light = not theme.dark()
        if self.light_screen == light:
            return
        self.light_screen = light
        self._format_cache.clear()
        mapping = LIGHT_ANSI if light else {v:k for k,v in LIGHT_ANSI.items()}
        theme.recolor(self.screen.document(), mapping)

    def _format_for_key(self, key: tuple[str, int]) -> QTextCharFormat:
        cached = self._format_cache.get(key)
        if cached is None:
            cached = QTextCharFormat()
            color = LIGHT_ANSI.get(key[0], key[0]) if self.light_screen else key[0]
            cached.setForeground(QColor(color))
            cached.setFontWeight(key[1])
            self._format_cache[key] = cached
        return cached

    def _load_line_model(self) -> None:
        block = self._output_cursor.block()
        text = block.text()
        self._line_text = list(text)
        self._line_formats = []
        cursor = QTextCursor(self.screen.document())
        cursor.setPosition(block.position())
        for character in text:
            char_format = cursor.charFormat()
            color = char_format.foreground().color()
            key = (color.name() if color.isValid() else "#cad3f5", char_format.fontWeight())
            if self.light_screen:
                key = (next((k for k, v in LIGHT_ANSI.items() if v == key[0]), key[0]), key[1])
            self._line_formats.append(key)
            cursor.setPosition(cursor.position() + self._qt_units(character))
        self._rendered_line_text = list(self._line_text)
        self._rendered_line_formats = list(self._line_formats)
        offset = max(0, self._output_cursor.position() - block.position())
        self._line_column = 0
        used_units = 0
        for character in text:
            char_units = self._qt_units(character)
            if used_units + char_units > offset:
                break
            used_units += char_units
            self._line_column += 1

    def _cap_line_model(self) -> None:
        excess = len(self._line_text) - self.screen.MAX_LINE_CHARS
        if excess <= 0:
            return
        if self._line_column <= excess:
            del self._line_text[self.screen.MAX_LINE_CHARS:]
            del self._line_formats[self.screen.MAX_LINE_CHARS:]
            self._line_column = min(self._line_column, self.screen.MAX_LINE_CHARS)
        else:
            del self._line_text[:excess]
            del self._line_formats[:excess]
            self._line_column -= excess
        self._trimmed_chars_pending_notice += excess

    def _commit_line_model(self) -> None:
        block = self._output_cursor.block()
        block_start = block.position()
        old_text = self._rendered_line_text
        old_formats = self._rendered_line_formats
        new_text = self._line_text
        new_formats = self._line_formats
        prefix = 0
        prefix_limit = min(len(old_text), len(new_text))
        while prefix < prefix_limit and (
            old_text[prefix] == new_text[prefix]
            and old_formats[prefix] == new_formats[prefix]
        ):
            prefix += 1
        suffix = 0
        suffix_limit = min(len(old_text) - prefix, len(new_text) - prefix)
        while suffix < suffix_limit and (
            old_text[len(old_text) - 1 - suffix] == new_text[len(new_text) - 1 - suffix]
            and old_formats[len(old_formats) - 1 - suffix] == new_formats[len(new_formats) - 1 - suffix]
        ):
            suffix += 1

        edit_cursor = QTextCursor(self.screen.document())
        edit_cursor.setPosition(block_start)
        if prefix < len(old_text) or prefix < len(new_text):
            old_end = len(old_text) - suffix
            new_end = len(new_text) - suffix
            start_position = block_start + self._qt_units("".join(old_text[:prefix]))
            end_position = block_start + self._qt_units("".join(old_text[:old_end]))
            edit_cursor.setPosition(start_position)
            edit_cursor.setPosition(end_position, QTextCursor.KeepAnchor)
            edit_cursor.removeSelectedText()

            index = prefix
            while index < new_end:
                key = new_formats[index]
                next_index = index + 1
                while next_index < new_end and new_formats[next_index] == key:
                    next_index += 1
                edit_cursor.insertText(
                    "".join(new_text[index:next_index]), self._format_for_key(key))
                index = next_index

        active_block = edit_cursor.block()
        target_column = min(self._line_column, len(new_text))
        target_position = active_block.position() + self._qt_units("".join(new_text[:target_column]))
        self._output_cursor = QTextCursor(self.screen.document())
        self._output_cursor.setPosition(target_position)
        self._rendered_line_text = list(new_text)
        self._rendered_line_formats = list(new_formats)
