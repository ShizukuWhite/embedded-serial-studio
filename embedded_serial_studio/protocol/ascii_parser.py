"""One numeric value per line parser."""

from __future__ import annotations

import math

from .base_parser import LineProtocolParser, SampleFrame


class AsciiLineParser(LineProtocolParser):
    def parse_line(self, line: str) -> SampleFrame | None:
        value = float(line)
        if not math.isfinite(value): raise ValueError("Non-finite value")
        return SampleFrame({"CH1": value})

