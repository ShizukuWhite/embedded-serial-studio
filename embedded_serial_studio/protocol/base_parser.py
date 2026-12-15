"""Common incremental parser interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SampleFrame:
    values: dict[str, float]


class ProtocolParser(ABC):
    @abstractmethod
    def feed(self, data: bytes) -> list[SampleFrame]:
        """Consume arbitrary byte chunks and return zero or more complete frames."""

    @abstractmethod
    def reset(self) -> None:
        """Discard an incomplete frame."""


class LineProtocolParser(ProtocolParser):
    def __init__(self, encoding: str = "utf-8", max_line_bytes: int = 65536) -> None:
        self.encoding = encoding
        self.max_line_bytes = max_line_bytes
        self._buffer = bytearray()

    def feed(self, data: bytes) -> list[SampleFrame]:
        self._buffer.extend(data)
        if len(self._buffer) > self.max_line_bytes and b"\n" not in self._buffer:
            del self._buffer[:-self.max_line_bytes]
        result = []
        while True:
            index = self._buffer.find(b"\n")
            if index < 0: break
            raw = bytes(self._buffer[:index]).rstrip(b"\r")
            del self._buffer[:index + 1]
            if not raw.strip(): continue
            try:
                frame = self.parse_line(raw.decode(self.encoding, "replace").strip())
            except (ValueError, OverflowError):
                continue
            if frame is not None: result.append(frame)
        return result

    def reset(self) -> None:
        self._buffer.clear()

    @abstractmethod
    def parse_line(self, line: str) -> SampleFrame | None:
        pass

