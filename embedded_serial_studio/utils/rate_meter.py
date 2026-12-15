"""Counter-delta throughput meter with optional smoothing."""

from __future__ import annotations

import time
from typing import Callable


class RateMeter:
    def __init__(self, smoothing: float = 0.35, clock: Callable[[], float] = time.monotonic) -> None:
        if not 0 < smoothing <= 1: raise ValueError("Smoothing must be in (0, 1].")
        self.smoothing = smoothing; self._clock = clock; self._last_time = clock(); self._last_rx = 0; self._last_tx = 0
        self.rx_rate = 0.0; self.tx_rate = 0.0

    def update(self, rx_total: int, tx_total: int, now: float | None = None) -> tuple[float, float]:
        moment = self._clock() if now is None else now; elapsed = moment - self._last_time
        if elapsed <= 0: return self.rx_rate, self.tx_rate
        raw_rx = max(0, rx_total - self._last_rx) / elapsed; raw_tx = max(0, tx_total - self._last_tx) / elapsed
        alpha = self.smoothing; self.rx_rate = alpha * raw_rx + (1 - alpha) * self.rx_rate; self.tx_rate = alpha * raw_tx + (1 - alpha) * self.tx_rate
        self._last_time = moment; self._last_rx = rx_total; self._last_tx = tx_total
        return self.rx_rate, self.tx_rate

    def reset(self, rx_total: int = 0, tx_total: int = 0, now: float | None = None) -> None:
        self._last_time = self._clock() if now is None else now; self._last_rx = rx_total; self._last_tx = tx_total; self.rx_rate = self.tx_rate = 0.0

