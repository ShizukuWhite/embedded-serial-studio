"""Streaming, resynchronizing configurable binary frame parser."""

from __future__ import annotations

import struct

from .base_parser import ProtocolParser, SampleFrame
from .binary_config import BinaryProtocolConfig, TYPE_FORMATS
from .checksums import calculate


class BinaryFrameParser(ProtocolParser):
    def __init__(self, config: BinaryProtocolConfig, observer=None) -> None:
        self.observer = observer
        config.validate(); self.config = config; self._buffer = bytearray()
        self.frames_parsed = 0; self.crc_errors = 0; self.malformed_frames = 0; self.discarded_bytes = 0

    def reset(self) -> None: self._buffer.clear()

    def feed(self, data: bytes) -> list[SampleFrame]:
        self._buffer.extend(data); result = []; header = self.config.header_bytes
        while True:
            position = self._buffer.find(header)
            if position < 0:
                keep = min(len(self._buffer), len(header) - 1); self.discarded_bytes += len(self._buffer) - keep
                if keep: del self._buffer[:-keep]
                else: self._buffer.clear()
                break
            if position:
                self.discarded_bytes += position; del self._buffer[:position]
            frame_size = self._frame_size()
            if frame_size is None: break
            if frame_size != len(header) + self.config.length_size + self.config.payload_size + self.config.checksum_size:
                if self.observer:
                    self.observer(bytes(self._buffer[:len(header)+self.config.length_size]), "Length", None)
                self.malformed_frames += 1; del self._buffer[0]; continue
            if len(self._buffer) < frame_size: break
            frame = bytes(self._buffer[:frame_size])
            valid = self._checksum_valid(frame)
            if self.observer:
                self.observer(frame, "OK" if valid else "Checksum error", self.expected)
            if not valid:
                self.crc_errors += 1; del self._buffer[0]; continue
            payload_start = len(header) + self.config.length_size
            payload_end = frame_size - self.config.checksum_size if self.config.checksum_size else frame_size
            payload = frame[payload_start:payload_end]
            if len(payload) != self.config.payload_size:
                self.malformed_frames += 1; del self._buffer[:frame_size]; continue
            try: values = self._unpack(payload)
            except (struct.error, ValueError, OverflowError):
                self.malformed_frames += 1; del self._buffer[:frame_size]; continue
            result.append(SampleFrame(values)); self.frames_parsed += 1; del self._buffer[:frame_size]
        return result

    def _frame_size(self) -> int | None:
        base = len(self.config.header_bytes)
        if self.config.length_size == 0: return base + self.config.payload_size + self.config.checksum_size
        if len(self._buffer) < base + self.config.length_size: return None
        code = "B" if self.config.length_type == "uint8" else "H"
        declared = struct.unpack_from(self.config.endian_prefix + code, self._buffer, base)[0]
        if self.config.length_includes == "Payload": total = base + self.config.length_size + declared + self.config.checksum_size
        elif self.config.length_includes == "Payload + Checksum": total = base + self.config.length_size + declared
        else: total = declared
        return total

    def _checksum_valid(self, frame: bytes) -> bool:
        size = self.config.checksum_size
        self.expected = None
        if not size: return True
        received_bytes = frame[-size:]
        received = int.from_bytes(received_bytes, "little" if self.config.endian == "Little" else "big")
        header_size = len(self.config.header_bytes); payload_end = len(frame) - size
        if self.config.checksum_scope == "Payload": start = header_size + self.config.length_size
        elif self.config.checksum_scope == "Length + Payload": start = header_size
        else: start = 0
        self.expected = calculate(self.config.checksum, frame[start:payload_end])
        return received == self.expected

    def _unpack(self, payload: bytes) -> dict[str, float]:
        result = {}; offset = 0
        for field in self.config.fields:
            value = struct.unpack_from(self.config.endian_prefix + TYPE_FORMATS[field.data_type], payload, offset)[0]
            result[field.name] = float(value) * field.scale + field.offset; offset += field.size
        return result

