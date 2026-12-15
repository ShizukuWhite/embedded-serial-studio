"""CH1=123,CH2=456 numeric parser."""

from __future__ import annotations

import math

from .base_parser import LineProtocolParser, SampleFrame


class KeyValueParser(LineProtocolParser):
    def parse_line(self, line: str) -> SampleFrame | None:
        result: dict[str, float] = {}
        for field in line.split(","):
            if "=" not in field: raise ValueError("Expected name=value")
            name, raw = field.split("=", 1)
            name = name.strip()
            value = float(raw.strip())
            if not name or not math.isfinite(value): raise ValueError("Invalid key/value sample")
            result[name] = value
        return SampleFrame(result) if result else None

