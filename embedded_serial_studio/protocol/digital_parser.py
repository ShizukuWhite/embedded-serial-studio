"""Parser for simple digital streams represented by raw or ASCII zero/one values."""

from __future__ import annotations

import numpy as np

from .base_parser import ProtocolParser, SampleFrame


class DigitalBitParser(ProtocolParser):
    """Turn every raw ``0x00``/``0x01`` or ASCII ``0``/``1`` into a sample.

    Whitespace and common separators are ignored. Unknown bytes are discarded so
    this parser remains useful with lightly formatted MCU debug streams.
    """

    _VALUES = {0x00: 0.0, 0x01: 1.0, ord("0"): 0.0, ord("1"): 1.0}
    _SEPARATORS = b" \t\r\n,;|"

    def feed_values(self, data: bytes) -> np.ndarray:
        """Parse a byte block into a compact value array without frame objects."""
        if not data:
            return np.empty(0, dtype=np.float64)
        raw = np.frombuffer(data, dtype=np.uint8)
        valid = (raw == 0) | (raw == 1) | (raw == ord("0")) | (raw == ord("1"))
        selected = raw[valid]
        return ((selected == 1) | (selected == ord("1"))).astype(np.float64)

    def feed(self, data: bytes) -> list[SampleFrame]:
        return [SampleFrame({"D0": float(value)}) for value in self.feed_values(data)]

    def reset(self) -> None:
        pass
