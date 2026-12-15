"""One byte-building path shared by monitor, timed and multi-send UIs."""

from __future__ import annotations

from embedded_serial_studio.encoding import EncodingError, EncodingManager


class PayloadBuilder:
    ENDINGS = {"No Ending": b"", "CR": b"\r", "LF": b"\n", "CRLF": b"\r\n"}

    @classmethod
    def build(cls, content: str, hex_mode: bool, line_ending: str,
              encoding: str = "UTF-8", errors: str = "replace") -> bytes:
        payload = EncodingManager.parse_hex(content) if hex_mode else EncodingManager.encode(content, encoding, errors)
        if not hex_mode:
            try:
                payload += cls.ENDINGS[line_ending]
            except KeyError as exc:
                raise EncodingError(f"Unknown line ending: {line_ending}") from exc
        if not payload:
            raise EncodingError("Nothing to send.")
        return payload

