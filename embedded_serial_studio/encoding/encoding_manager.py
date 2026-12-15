"""Centralized text/byte conversion and HEX parsing."""

from __future__ import annotations

import re


class EncodingError(ValueError):
    """Raised for invalid encoding selections or input."""


class EncodingManager:
    ENCODINGS = {
        "ASCII": "ascii",
        "UTF-8": "utf-8",
        "UTF-16 LE": "utf-16-le",
        "UTF-16 BE": "utf-16-be",
        "GBK": "gbk",
        "GB2312": "gb2312",
        "GB18030": "gb18030",
        "Big5": "big5",
        "Latin-1": "latin-1",
    }
    ERROR_POLICIES = ("strict", "ignore", "replace")

    @classmethod
    def codec(cls, name: str) -> str:
        try:
            return cls.ENCODINGS[name]
        except KeyError as exc:
            raise EncodingError(f"Unsupported encoding: {name}") from exc

    @classmethod
    def decode(cls, data: bytes, encoding: str, errors: str = "replace") -> str:
        cls._validate_errors(errors)
        try:
            return data.decode(cls.codec(encoding), errors=errors)
        except UnicodeError as exc:
            raise EncodingError(f"Cannot decode data as {encoding}: {exc}") from exc

    @classmethod
    def encode(cls, text: str, encoding: str, errors: str = "replace") -> bytes:
        cls._validate_errors(errors)
        try:
            return text.encode(cls.codec(encoding), errors=errors)
        except UnicodeError as exc:
            raise EncodingError(f"Cannot encode text as {encoding}: {exc}") from exc

    @staticmethod
    def parse_hex(text: str) -> bytes:
        """Parse whitespace-separated or compact hexadecimal input."""
        compact = re.sub(r"\s+", "", text)
        if not compact:
            return b""
        if len(compact) % 2:
            raise EncodingError("HEX input must contain complete byte pairs.")
        if not re.fullmatch(r"[0-9a-fA-F]+", compact):
            raise EncodingError("HEX input contains non-hexadecimal characters.")
        return bytes.fromhex(compact)

    @classmethod
    def _validate_errors(cls, errors: str) -> None:
        if errors not in cls.ERROR_POLICIES:
            raise EncodingError(f"Unsupported error policy: {errors}")

