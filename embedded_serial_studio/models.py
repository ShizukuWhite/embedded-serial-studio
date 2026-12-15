"""Shared, UI-independent data models."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class MessageDirection(str, Enum):
    RX = "RX"
    TX = "TX"
    SYSTEM = "SYSTEM"
    ERROR = "ERROR"


@dataclass(frozen=True, slots=True)
class SerialMessage:
    """One immutable communication event; raw bytes remain authoritative."""

    timestamp: datetime
    direction: MessageDirection
    raw_data: bytes
    port: str = ""
    decoded_text: str | None = None


@dataclass(slots=True)
class Counters:
    rx_bytes: int = 0
    tx_bytes: int = 0
    rx_packets: int = 0
    tx_packets: int = 0

    def clear(self) -> None:
        self.rx_bytes = self.tx_bytes = 0
        self.rx_packets = self.tx_packets = 0

