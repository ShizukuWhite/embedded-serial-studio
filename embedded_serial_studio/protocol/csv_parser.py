"""Comma-separated numeric channel parser."""

from __future__ import annotations

import csv
import math

from .base_parser import LineProtocolParser, SampleFrame


class CsvParser(LineProtocolParser):
    def parse_line(self, line: str) -> SampleFrame | None:
        values = next(csv.reader([line], skipinitialspace=True))
        numbers = [float(item) for item in values]
        if not numbers or not all(math.isfinite(value) for value in numbers):
            raise ValueError("Invalid CSV sample")
        return SampleFrame({f"CH{index + 1}": value for index, value in enumerate(numbers)})

