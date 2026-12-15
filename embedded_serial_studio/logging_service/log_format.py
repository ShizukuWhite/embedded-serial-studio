"""Stable text and lossless raw-byte communication log formats."""

from __future__ import annotations

from enum import Enum
import json
from pathlib import Path

from embedded_serial_studio.models import SerialMessage


class LogFormat(str, Enum):
    TEXT = "text"
    RAW_JSONL = "raw_jsonl"


def format_for_path(path: Path) -> LogFormat:
    return LogFormat.RAW_JSONL if path.suffix.lower() == ".jsonl" else LogFormat.TEXT


def serialize_message(message: SerialMessage, log_format: LogFormat) -> str:
    """Serialize one message without adding a line terminator."""
    if log_format is LogFormat.RAW_JSONL:
        record: dict[str, object] = {
            "version": 1,
            "timestamp": message.timestamp.isoformat(timespec="milliseconds"),
            "direction": message.direction.value,
            "port": message.port,
            "raw_hex": message.raw_data.hex().upper(),
        }
        if message.decoded_text is not None:
            record["decoded_text"] = message.decoded_text
        return json.dumps(record, ensure_ascii=False, separators=(",", ":"))

    text = message.decoded_text
    if text is None:
        text = message.raw_data.hex(" ").upper()
    safe = text.replace("\r", "\\r").replace("\n", "\\n")
    stamp = message.timestamp.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    port = f"[{message.port}] " if message.port else ""
    return f"{stamp} {port}{message.direction.value} {safe}"
