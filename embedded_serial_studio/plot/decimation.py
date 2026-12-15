"""Chronological min/max envelope decimation for plotted samples."""

from __future__ import annotations

import numpy as np


def minmax_decimate(
    indices: np.ndarray,
    values: np.ndarray,
    max_points: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Return a bounded chronological envelope, preserving narrow extrema.

    Each bucket contributes its first and last source sample, plus its finite
    minimum and maximum. A bucket containing invalid samples also contributes
    one NaN separator so a plotted line cannot silently bridge that gap. Thus
    finite data stays within ``max_points``; invalid buckets may each add one
    documented separator point.
    """
    if max_points < 4:
        raise ValueError("max_points must be at least 4.")

    x = np.asarray(indices)
    y = np.asarray(values)
    if x.ndim != 1 or y.ndim != 1 or len(x) != len(y):
        raise ValueError("indices and values must be one-dimensional arrays of equal length.")
    if len(x) == 0:
        return x.copy(), y.copy()
    if len(x) <= max_points:
        return x.copy(), y.copy()

    bucket_count = max(1, max_points // 4)
    output: list[tuple[int, int, object]] = []
    boundaries = np.linspace(0, len(x), bucket_count + 1, dtype=np.int64)
    for bucket_number in range(bucket_count):
        start = int(boundaries[bucket_number])
        stop = int(boundaries[bucket_number + 1])
        bucket_values = y[start:stop]

        selected = {start, stop - 1}
        finite_positions = np.flatnonzero(np.isfinite(bucket_values))
        if finite_positions.size:
            finite_values = bucket_values[finite_positions]
            selected.add(start + int(finite_positions[np.argmin(finite_values)]))
            selected.add(start + int(finite_positions[np.argmax(finite_values)]))

        for source_position in selected:
            output.append((int(x[source_position]), 0, y[source_position]))

        invalid_positions = np.flatnonzero(~np.isfinite(bucket_values))
        if invalid_positions.size:
            gap_position = start + int(invalid_positions[0])
            output.append((int(x[gap_position]), 1, np.nan))

    output.sort(key=lambda sample: (sample[0], sample[1]))
    out_x = np.fromiter((sample[0] for sample in output), dtype=x.dtype, count=len(output))
    out_y = np.asarray([sample[2] for sample in output], dtype=np.result_type(y.dtype, np.float64))
    return out_x, out_y
