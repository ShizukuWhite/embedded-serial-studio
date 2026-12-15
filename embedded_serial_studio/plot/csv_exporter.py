"""Snapshot export for external analysis."""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np


def export_snapshot(path: Path, snapshot: dict[str, tuple[np.ndarray, np.ndarray]],
                    sample_rate_hz: float = 1000.0) -> None:
    names = list(snapshot)
    rows: dict[int, dict[str, float]] = {}
    for name in names:
        indices, values = snapshot[name]
        for index, value in zip(indices, values):
            rows.setdefault(int(index), {})[name] = float(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle); writer.writerow(["Sample", "Time", *names])
        for index in sorted(rows):
            time_value = index / sample_rate_hz if sample_rate_hz > 0 else index
            writer.writerow([index, f"{time_value:.9f}", *[rows[index].get(name, "") for name in names]])

