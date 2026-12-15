"""Synthetic Qt event-loop replay for the monitor and ANSI terminal views."""

from __future__ import annotations

import argparse
from datetime import datetime
import json
import math
import os
import sys
from time import perf_counter


def _build_text(size: int, pattern: str) -> str:
    if pattern == "lines":
        unit = "serial sample 0123456789\r\n"
    elif pattern == "ansi":
        unit = "\x1b[32mdata\x1b[0m\r"
    else:
        unit = "x"
    return (unit * math.ceil(size / len(unit)))[:size]


def _percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, math.ceil(fraction * len(ordered)) - 1))
    return ordered[index]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--view", choices=("terminal", "monitor"), default="terminal")
    parser.add_argument("--pattern", choices=("plain", "lines", "ansi", "binary"), default="plain")
    parser.add_argument("--chars", type=int, default=262_144,
                        help="Synthetic input size in characters (default: 262144).")
    parser.add_argument("--display-mode", choices=("Text", "HEX", "HEX + ASCII", "Decimal", "Binary"),
                        default="Text", help="Monitor representation when --view monitor.")
    parser.add_argument("--include-filter", default="",
                        help="Optional monitor filter; matching happens before render slicing.")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--visible", action="store_true",
                        help="Show the test window instead of using Qt offscreen mode.")
    args = parser.parse_args()
    if args.chars <= 0 or args.timeout <= 0:
        parser.error("--chars and --timeout must be positive")
    if not args.visible:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from embedded_serial_studio.models import MessageDirection, SerialMessage
    from embedded_serial_studio.ui.terminal_emulator_widget import TerminalEmulatorWidget
    from embedded_serial_studio.ui.terminal_widget import TerminalWidget

    app = QApplication.instance() or QApplication(sys.argv[:1])
    if args.view == "terminal":
        widget = TerminalEmulatorWidget()
        text = _build_text(args.chars, args.pattern)
        if args.pattern == "binary":
            text = bytes(range(256)).decode("utf-8", "replace")
            text = (text * math.ceil(args.chars / max(1, len(text))))[:args.chars]
        input_size = len(text)
    else:
        widget = TerminalWidget()
        widget.timestamp_check.setChecked(False)
        widget.display_mode.setCurrentText(args.display_mode)
        widget.filter_edit.setText(args.include_filter)
        if args.pattern == "binary":
            raw = (bytes(range(256)) * math.ceil(args.chars / 256))[:args.chars]
        else:
            raw = _build_text(args.chars, args.pattern).encode("utf-8", "replace")[:args.chars]
        text = ""
        input_size = len(raw)

    widget.resize(900, 620)
    widget.show()
    app.processEvents()

    heartbeat_gaps: list[float] = []
    previous_heartbeat = perf_counter()

    def record_heartbeat() -> None:
        nonlocal previous_heartbeat
        now = perf_counter()
        heartbeat_gaps.append((now - previous_heartbeat) * 1000)
        previous_heartbeat = now

    heartbeat = QTimer()
    heartbeat.setInterval(10)
    heartbeat.timeout.connect(record_heartbeat)
    heartbeat.start()

    started = perf_counter()
    if args.view == "terminal":
        widget.enqueue_text(text)
    else:
        now = datetime.now()
        raw_chunk_size = 4_096
        messages = []
        for offset in range(0, len(raw), raw_chunk_size):
            chunk = raw[offset:offset + raw_chunk_size]
            messages.append(SerialMessage(
                now, MessageDirection.RX, chunk, "SYNTHETIC",
                chunk.decode("utf-8", "replace"),
            ))
        widget.enqueue_many(messages)

    deadline = started + args.timeout
    pending = True
    while perf_counter() < deadline:
        if args.view == "terminal":
            pending = widget._pending_chars > 0
        else:
            pending = bool(widget._queue or widget._render_queue)
        if not pending:
            break
        app.processEvents()

    elapsed_ms = (perf_counter() - started) * 1000
    timed_out = pending
    if args.view == "terminal":
        document_chars = widget.screen.document().characterCount() - 1
        block = widget._output_cursor.block()
        max_block_chars = len(block.text())
        queued = widget._pending_chars
    else:
        document_chars = widget.output.document().characterCount() - 1
        current = widget.output.document().begin()
        block_lengths = []
        while current.isValid():
            block_lengths.append(len(current.text()))
            current = current.next()
        max_block_chars = max(block_lengths, default=0)
        queued = widget._queued_bytes + widget._render_queue_chars

    heartbeat.stop()
    result = {
        "view": args.view,
        "pattern": args.pattern,
        "input_units": input_size,
        "elapsed_ms": round(elapsed_ms, 2),
        "ui_heartbeat_p95_ms": round(_percentile(heartbeat_gaps, 0.95) or 0.0, 2),
        "ui_heartbeat_max_ms": round(max(heartbeat_gaps, default=0.0), 2),
        "queued_units_after_run": queued,
        "document_chars": document_chars,
        "active_or_max_block_chars": max_block_chars,
        "timed_out": timed_out,
        "note": "Synthetic Qt replay only; not a physical serial-device test.",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    widget.close()
    return 1 if timed_out else 0


if __name__ == "__main__":
    raise SystemExit(main())
