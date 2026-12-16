"""Bounded all-port history for one-off exports, independent of streaming logs."""
from collections import deque
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile
from PySide6.QtWidgets import QFileDialog, QMessageBox

from embedded_serial_studio.logging_service.log_format import format_for_path, serialize_message


class RecentTraffic:
    def __init__(self):
        self.events = deque()
        self.size = 0

    def append(self, message):
        self.events.append(message)
        self.size += len(message.raw_data)
        while len(self.events) > 10000 or self.size > 4 * 1048576:
            self.size -= len(self.events.popleft().raw_data)

    def clear(self):
        self.events.clear()
        self.size = 0


def export_recent(window):
    tr = window.translator.text
    window._flush_pending_messages()
    events = tuple(window.recent.events)
    if not events:
        QMessageBox.information(window, tr("Logging"), tr("No recent RX/TX data"))
        return
    raw = tr("Raw Bytes JSON Lines (*.jsonl)")
    txt = tr("Text Log (*.txt)")
    name, selected = QFileDialog.getSaveFileName(
        window, tr("Export all ports · {count} records", count=len(events)),
        datetime.now().strftime("traffic_%Y%m%d_%H%M%S"), f"{raw};;{txt}")
    if not name:
        return
    path = Path(name)
    if not path.suffix:
        path = path.with_suffix('.txt' if selected == txt else '.jsonl')
        if path.exists():
            QMessageBox.warning(window, tr("Logging"), tr("Choose a new file name"))
            return
    if path.suffix.lower() not in ('.jsonl', '.txt'):
        QMessageBox.warning(window, tr("Logging"), tr("Use .jsonl or .txt"))
        return
    logger = window.logger
    if path in (logger.path, logger.volume_info[0], window.replay.path):
        QMessageBox.warning(window, tr("Logging"), tr("Choose a new file name"))
        return
    target = QSaveFile(str(path))
    if not target.open(QIODevice.WriteOnly):
        QMessageBox.warning(window, tr("Logging"), target.errorString())
        return
    fmt = format_for_path(path)
    for event in events:
        data = (serialize_message(event, fmt) + '\n').encode('utf-8')
        if target.write(data) != len(data):
            error = target.errorString()
            target.cancelWriting()
            QMessageBox.warning(window, tr("Logging"), error)
            return
    if not target.commit():
        QMessageBox.warning(window, tr("Logging"), target.errorString())
        return
    window.statusBar().showMessage(tr("Exported {count} records to {path}", count=len(events), path=path), 8000)
