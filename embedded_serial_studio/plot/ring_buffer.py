"""Thread-safe fixed-capacity sample storage with rolling statistics."""

from __future__ import annotations

from collections import deque
import math
import threading

import numpy as np

from .decimation import minmax_decimate
from embedded_serial_studio.protocol import SampleFrame


_SUM_REBASE_INTERVAL = 65_536


class ChannelRingBuffer:
    def __init__(self, capacity: int = 100_000) -> None:
        if capacity <= 0:
            raise ValueError("Capacity must be positive.")
        self.capacity = capacity
        self._values = np.empty(capacity, dtype=np.float64)
        self._indices = np.empty(capacity, dtype=np.int64)
        self._size = 0
        self._write = 0
        self._sequence = 0
        self._binary_values = True
        self._stats_scan_dirty = False

        self._current = 0.0
        self._finite_sum = 0.0
        self._finite_count = 0
        self._nan_count = 0
        self._positive_inf_count = 0
        self._negative_inf_count = 0
        self._min_queue: deque[tuple[int, float]] = deque()
        self._max_queue: deque[tuple[int, float]] = deque()

    def append(self, index: int, value: float) -> None:
        value = float(value)
        if value not in (0.0, 1.0):
            self._binary_values = False
        sequence = self._sequence

        if self._size == self.capacity:
            evicted_sequence = sequence - self.capacity
            evicted_value = float(self._values[self._write])
            self._remove_stat_value(evicted_value)
            if not self._stats_scan_dirty:
                while self._min_queue and self._min_queue[0][0] <= evicted_sequence:
                    self._min_queue.popleft()
                while self._max_queue and self._max_queue[0][0] <= evicted_sequence:
                    self._max_queue.popleft()
        else:
            self._size += 1

        self._indices[self._write] = index
        self._values[self._write] = value
        self._write = (self._write + 1) % self.capacity
        self._current = value
        self._add_stat_value(sequence, value)
        self._sequence += 1

        if self._sequence % _SUM_REBASE_INTERVAL == 0:
            self._rebase_finite_sum()

    def append_values(self, first_index: int, values: np.ndarray) -> None:
        """Append one contiguous channel batch without allocating SampleFrame objects."""
        values = np.asarray(values, dtype=np.float64).reshape(-1)
        if values.size == 0:
            return
        indices = np.arange(first_index, first_index + values.size, dtype=np.int64)
        self.append_indexed_values(indices, values)

    def append_indexed_values(self, indices: np.ndarray, values: np.ndarray) -> None:
        """Append a sparse or contiguous channel batch with one stats update."""
        indices = np.asarray(indices, dtype=np.int64).reshape(-1)
        values = np.asarray(values, dtype=np.float64).reshape(-1)
        if values.size == 0:
            return
        if indices.size != values.size:
            raise ValueError("Sample indices and values must have the same length.")
        if self._binary_values and np.all((values == 0.0) | (values == 1.0)):
            self._append_binary_indexed_values(indices, values)
            return
        self._append_general_indexed_values(indices, values)

    def _append_binary_indexed_values(self, indices: np.ndarray, values: np.ndarray) -> None:
        """Vectorized ring write and rolling-stat rebuild for digital 0/1 samples."""
        count = int(values.size)
        new_sequence = self._sequence + count
        new_size = min(self.capacity, self._size + count)
        retained_old_count = max(0, new_size - count)
        if retained_old_count:
            old_indices, old_values = self._tail_arrays(retained_old_count)
        else:
            old_indices = np.empty(0, dtype=np.int64)
            old_values = np.empty(0, dtype=np.float64)

        retained_new_count = new_size - retained_old_count
        retained_values = values[-retained_new_count:]
        new_indices = indices[-retained_new_count:]
        final_values = np.concatenate((old_values, retained_values))
        final_indices = np.concatenate((old_indices, new_indices))

        new_write = (self._write + count) % self.capacity
        physical_start = (new_write - new_size) % self.capacity
        first_count = min(new_size, self.capacity - physical_start)
        self._values[physical_start:physical_start + first_count] = final_values[:first_count]
        self._indices[physical_start:physical_start + first_count] = final_indices[:first_count]
        if first_count < new_size:
            remainder = new_size - first_count
            self._values[:remainder] = final_values[first_count:]
            self._indices[:remainder] = final_indices[first_count:]

        self._size = new_size
        self._write = new_write
        self._sequence = new_sequence
        self._current = float(final_values[-1])
        self._finite_sum = float(np.sum(final_values))
        self._finite_count = new_size
        self._nan_count = 0
        self._positive_inf_count = 0
        self._negative_inf_count = 0

        sequence_base = new_sequence - new_size
        zero_positions = np.flatnonzero(final_values == 0.0)
        one_positions = np.flatnonzero(final_values == 1.0)
        last_zero = int(zero_positions[-1]) if zero_positions.size else -1
        last_one = int(one_positions[-1]) if one_positions.size else -1

        if last_zero >= 0:
            self._min_queue = deque([(sequence_base + last_zero, 0.0)])
            if last_one > last_zero:
                self._min_queue.append((sequence_base + last_one, 1.0))
        else:
            self._min_queue = deque([(sequence_base + last_one, 1.0)])
        if last_one >= 0:
            self._max_queue = deque([(sequence_base + last_one, 1.0)])
            if last_zero > last_one:
                self._max_queue.append((sequence_base + last_zero, 0.0))
        else:
            self._max_queue = deque([(sequence_base + last_zero, 0.0)])

    def _append_general_indexed_values(self, indices: np.ndarray, values: np.ndarray) -> None:
        count = int(values.size)
        old_sequence = self._sequence
        new_sequence = old_sequence + count
        new_size = min(self.capacity, self._size + count)
        retained_old_count = max(0, new_size - count)
        evicted_old_count = self._size - retained_old_count

        if evicted_old_count:
            evicted_values = self._head_values(evicted_old_count)
            self._remove_stat_values(evicted_values)
        if retained_old_count:
            old_indices, old_values = self._tail_arrays(retained_old_count)
        else:
            old_indices = np.empty(0, dtype=np.int64)
            old_values = np.empty(0, dtype=np.float64)

        retained_new_count = new_size - retained_old_count
        retained_values = values[-retained_new_count:]
        retained_indices = indices[-retained_new_count:]
        self._add_stat_values(retained_values)
        final_values = np.concatenate((old_values, retained_values))
        final_indices = np.concatenate((old_indices, retained_indices))

        new_write = (self._write + count) % self.capacity
        physical_start = (new_write - new_size) % self.capacity
        first_count = min(new_size, self.capacity - physical_start)
        self._values[physical_start:physical_start + first_count] = final_values[:first_count]
        self._indices[physical_start:physical_start + first_count] = final_indices[:first_count]
        if first_count < new_size:
            remainder = new_size - first_count
            self._values[:remainder] = final_values[first_count:]
            self._indices[:remainder] = final_indices[first_count:]

        self._size = new_size
        self._write = new_write
        self._sequence = new_sequence
        self._current = float(values[-1])
        self._binary_values = False
        self._stats_scan_dirty = True
        if new_sequence // _SUM_REBASE_INTERVAL > old_sequence // _SUM_REBASE_INTERVAL:
            self._rebase_finite_sum()

    def _remove_stat_values(self, values: np.ndarray) -> None:
        self._nan_count -= int(np.count_nonzero(np.isnan(values)))
        self._positive_inf_count -= int(np.count_nonzero(np.isposinf(values)))
        self._negative_inf_count -= int(np.count_nonzero(np.isneginf(values)))
        finite = values[np.isfinite(values)]
        self._finite_sum -= float(np.sum(finite))
        self._finite_count -= int(finite.size)

    def _add_stat_values(self, values: np.ndarray) -> None:
        self._nan_count += int(np.count_nonzero(np.isnan(values)))
        self._positive_inf_count += int(np.count_nonzero(np.isposinf(values)))
        self._negative_inf_count += int(np.count_nonzero(np.isneginf(values)))
        finite = values[np.isfinite(values)]
        self._finite_sum += float(np.sum(finite))
        self._finite_count += int(finite.size)

    def _tail_arrays(self, count: int) -> tuple[np.ndarray, np.ndarray]:
        start = (self._write - count) % self.capacity
        first_count = min(count, self.capacity - start)
        if first_count == count:
            return (
                self._indices[start:start + count].copy(),
                self._values[start:start + count].copy(),
            )
        return (
            np.concatenate((self._indices[start:], self._indices[:count - first_count])),
            np.concatenate((self._values[start:], self._values[:count - first_count])),
        )

    def _head_values(self, count: int) -> np.ndarray:
        start = (self._write - self._size) % self.capacity
        first_count = min(count, self.capacity - start)
        if first_count == count:
            return self._values[start:start + count].copy()
        return np.concatenate((self._values[start:], self._values[:count - first_count]))

    def _add_stat_value(self, sequence: int, value: float) -> None:
        if math.isnan(value):
            self._nan_count += 1
            return
        if value == math.inf:
            self._positive_inf_count += 1
        elif value == -math.inf:
            self._negative_inf_count += 1
        else:
            self._finite_sum += value
            self._finite_count += 1

        if not self._stats_scan_dirty:
            while self._min_queue and self._min_queue[-1][1] >= value:
                self._min_queue.pop()
            self._min_queue.append((sequence, value))
            while self._max_queue and self._max_queue[-1][1] <= value:
                self._max_queue.pop()
            self._max_queue.append((sequence, value))

    def _remove_stat_value(self, value: float) -> None:
        if math.isnan(value):
            self._nan_count -= 1
        elif value == math.inf:
            self._positive_inf_count -= 1
        elif value == -math.inf:
            self._negative_inf_count -= 1
        else:
            self._finite_sum -= value
            self._finite_count -= 1

    def _rebase_finite_sum(self) -> None:
        start = (self._write - self._size) % self.capacity
        if self._stats_scan_dirty:
            first_count = min(self._size, self.capacity - start)
            first = self._values[start:start + first_count]
            self._finite_sum = float(np.sum(first[np.isfinite(first)]))
            if first_count < self._size:
                second = self._values[:self._size - first_count]
                self._finite_sum += float(np.sum(second[np.isfinite(second)]))
            return
        retained_finite = [
            float(self._values[(start + offset) % self.capacity])
            for offset in range(self._size)
            if math.isfinite(float(self._values[(start + offset) % self.capacity]))
        ]
        self._finite_sum = math.fsum(retained_finite)

    def stats(self) -> tuple[float, float, float, float] | None:
        if self._size == 0:
            return None
        if self._nan_count:
            return (self._current, math.nan, math.nan, math.nan)

        if self._stats_scan_dirty:
            minimum, maximum = self._scan_min_max()
        else:
            minimum = self._min_queue[0][1]
            maximum = self._max_queue[0][1]
        if self._positive_inf_count and self._negative_inf_count:
            average = math.nan
        elif self._positive_inf_count:
            average = math.inf
        elif self._negative_inf_count:
            average = -math.inf
        else:
            average = self._finite_sum / self._finite_count
        return (self._current, minimum, maximum, average)

    def _scan_min_max(self) -> tuple[float, float]:
        start = (self._write - self._size) % self.capacity
        first_count = min(self._size, self.capacity - start)
        first = self._values[start:start + first_count]
        minimum = float(np.min(first)); maximum = float(np.max(first))
        if first_count < self._size:
            second = self._values[:self._size - first_count]
            minimum = min(minimum, float(np.min(second)))
            maximum = max(maximum, float(np.max(second)))
        return minimum, maximum

    def arrays(self) -> tuple[np.ndarray, np.ndarray]:
        if self._size == 0:
            return np.empty(0, dtype=np.int64), np.empty(0, dtype=np.float64)
        start = (self._write - self._size) % self.capacity
        if start + self._size <= self.capacity:
            return (
                self._indices[start:start + self._size].copy(),
                self._values[start:start + self._size].copy(),
            )
        first = self.capacity - start
        return (
            np.concatenate((self._indices[start:], self._indices[:self._size - first])),
            np.concatenate((self._values[start:], self._values[:self._size - first])),
        )

    def window_arrays(self, start_index: int, end_index: int) -> tuple[np.ndarray, np.ndarray]:
        """Copy only retained channel samples whose global indices are in range."""
        if self._size == 0 or start_index > end_index:
            return np.empty(0, dtype=np.int64), np.empty(0, dtype=np.float64)

        oldest = (self._write - self._size) % self.capacity

        def lower_bound(target: int) -> int:
            low = 0
            high = self._size
            while low < high:
                middle = (low + high) // 2
                physical = (oldest + middle) % self.capacity
                if int(self._indices[physical]) < target:
                    low = middle + 1
                else:
                    high = middle
            return low

        def upper_bound(target: int) -> int:
            low = 0
            high = self._size
            while low < high:
                middle = (low + high) // 2
                physical = (oldest + middle) % self.capacity
                if int(self._indices[physical]) <= target:
                    low = middle + 1
                else:
                    high = middle
            return low

        first = lower_bound(start_index)
        last = upper_bound(end_index)
        count = last - first
        if count <= 0:
            return np.empty(0, dtype=np.int64), np.empty(0, dtype=np.float64)

        physical_start = (oldest + first) % self.capacity
        first_count = min(count, self.capacity - physical_start)
        if first_count == count:
            return (
                self._indices[physical_start:physical_start + count].copy(),
                self._values[physical_start:physical_start + count].copy(),
            )
        return (
            np.concatenate((
                self._indices[physical_start:],
                self._indices[:count - first_count],
            )),
            np.concatenate((
                self._values[physical_start:],
                self._values[:count - first_count],
            )),
        )

    def clear(self) -> None:
        self._size = 0
        self._write = 0
        self._sequence = 0
        self._binary_values = True
        self._stats_scan_dirty = False
        self._current = 0.0
        self._finite_sum = 0.0
        self._finite_count = 0
        self._nan_count = 0
        self._positive_inf_count = 0
        self._negative_inf_count = 0
        self._min_queue.clear()
        self._max_queue.clear()


class MultiChannelBuffer:
    def __init__(self, capacity: int = 100_000) -> None:
        if capacity <= 0:
            raise ValueError("Capacity must be positive.")
        self.capacity = capacity
        self._channels: dict[str, ChannelRingBuffer] = {}
        self._sample_index = 0
        self._lock = threading.RLock()

    @property
    def channel_names(self) -> list[str]:
        with self._lock:
            return list(self._channels)

    @property
    def sample_index(self) -> int:
        with self._lock:
            return self._sample_index

    def append(self, frame: SampleFrame) -> None:
        with self._lock:
            index = self._sample_index
            self._sample_index += 1
            for name, value in frame.values.items():
                self._channels.setdefault(name, ChannelRingBuffer(self.capacity)).append(index, value)

    def append_frames(self, frames: list[SampleFrame]) -> None:
        """Append parser output in per-channel batches rather than per-frame locks."""
        if not frames:
            return
        with self._lock:
            first_index = self._sample_index
            grouped: dict[str, tuple[list[int], list[float]]] = {}
            for offset, frame in enumerate(frames):
                sample_index = first_index + offset
                for name, value in frame.values.items():
                    group = grouped.get(name)
                    if group is None:
                        group = ([], [])
                        grouped[name] = group
                    channel_indices, channel_values = group
                    channel_indices.append(sample_index)
                    channel_values.append(float(value))
            self._sample_index += len(frames)
            for name, (channel_indices, channel_values) in grouped.items():
                self._channels.setdefault(name, ChannelRingBuffer(self.capacity)).append_indexed_values(
                    np.asarray(channel_indices, dtype=np.int64),
                    np.asarray(channel_values, dtype=np.float64),
                )

    def append_values(self, name: str, values: np.ndarray) -> None:
        """Append a batch for one channel while holding the buffer lock once."""
        values = np.asarray(values, dtype=np.float64).reshape(-1)
        if values.size == 0:
            return
        with self._lock:
            first_index = self._sample_index
            self._sample_index += int(values.size)
            self._channels.setdefault(name, ChannelRingBuffer(self.capacity)).append_values(
                first_index, values,
            )

    def snapshot(self) -> dict[str, tuple[np.ndarray, np.ndarray]]:
        with self._lock:
            return {name: buffer.arrays() for name, buffer in self._channels.items()}

    def window_snapshot(
        self,
        start_index: int,
        end_index: int,
        max_points: int,
    ) -> dict[str, tuple[np.ndarray, np.ndarray]]:
        with self._lock:
            result = {}
            for name, buffer in self._channels.items():
                indices, values = buffer.window_arrays(start_index, end_index)
                result[name] = minmax_decimate(indices, values, max_points)
            return result

    def stats(self, name: str) -> tuple[float, float, float, float] | None:
        with self._lock:
            buffer = self._channels.get(name)
            return None if buffer is None else buffer.stats()

    def clear(self) -> None:
        with self._lock:
            self._channels.clear()
            self._sample_index = 0
