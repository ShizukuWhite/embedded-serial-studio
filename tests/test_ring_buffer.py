import math
import unittest
from unittest.mock import patch

import numpy as np

from embedded_serial_studio.plot import ChannelRingBuffer, MultiChannelBuffer
from embedded_serial_studio.protocol import SampleFrame


class RingBufferTests(unittest.TestCase):
    def test_wrap_preserves_latest_samples(self):
        buffer = ChannelRingBuffer(3)
        for index in range(5): buffer.append(index, index * 10.0)
        indices, values = buffer.arrays()
        np.testing.assert_array_equal(indices, [2, 3, 4])
        np.testing.assert_array_equal(values, [20.0, 30.0, 40.0])

    def test_multi_channel_stats(self):
        buffer = MultiChannelBuffer(10)
        buffer.append(SampleFrame({"CH1": 1, "CH2": 10}))
        buffer.append(SampleFrame({"CH1": 3, "CH2": 20}))
        self.assertEqual(buffer.stats("CH1"), (3.0, 1.0, 3.0, 2.0))
        self.assertEqual(buffer.channel_names, ["CH1", "CH2"])

    def test_clear_resets_index_and_channels(self):
        buffer = MultiChannelBuffer(10); buffer.append(SampleFrame({"CH1": 1})); buffer.clear()
        self.assertEqual(buffer.sample_index, 0); self.assertEqual(buffer.channel_names, [])

    def test_bulk_channel_append_preserves_global_indices_wrap_and_stats(self):
        buffer = MultiChannelBuffer(3)
        buffer.append_values("CH", np.array([0.0, 1.0, 0.0, 1.0]))
        indices, values = buffer.snapshot()["CH"]

        np.testing.assert_array_equal(indices, [1, 2, 3])
        np.testing.assert_array_equal(values, [1.0, 0.0, 1.0])
        self.assertEqual(buffer.sample_index, 4)
        self.assertEqual(buffer.stats("CH"), (1.0, 0.0, 1.0, 2 / 3))

    def test_binary_bulk_append_matches_scalar_ring_across_wraps(self):
        rng = np.random.default_rng(41)
        values = rng.integers(0, 2, size=80).astype(np.float64)
        bulk = MultiChannelBuffer(7)
        scalar = MultiChannelBuffer(7)
        offset = 0
        for size in (3, 1, 9, 2, 17, 4, 23, 21):
            chunk = values[offset:offset + size]
            bulk.append_values("D0", chunk)
            for value in chunk:
                scalar.append(SampleFrame({"D0": value}))
            offset += size
            np.testing.assert_array_equal(bulk.snapshot()["D0"][0], scalar.snapshot()["D0"][0])
            np.testing.assert_array_equal(bulk.snapshot()["D0"][1], scalar.snapshot()["D0"][1])
            self.assertEqual(bulk.stats("D0"), scalar.stats("D0"))

    def test_batched_sparse_frames_match_scalar_append_and_statistics(self):
        frames = [
            SampleFrame({"A": 1.0, "B": 10.0}),
            SampleFrame({"A": math.nan}),
            SampleFrame({}),
            SampleFrame({"A": 4.0, "B": -math.inf}),
            SampleFrame({"A": 5.0, "B": math.inf}),
            SampleFrame({"A": -2.0, "B": 8.0}),
        ]
        batched = MultiChannelBuffer(3)
        scalar = MultiChannelBuffer(3)

        batched.append_frames(frames)
        for frame in frames:
            scalar.append(frame)

        self.assertEqual(batched.sample_index, scalar.sample_index)
        self.assertEqual(batched.channel_names, scalar.channel_names)
        for name in scalar.channel_names:
            for actual, expected in zip(batched.snapshot()[name], scalar.snapshot()[name]):
                np.testing.assert_array_equal(actual, expected)
            np.testing.assert_allclose(batched.stats(name), scalar.stats(name), equal_nan=True)

    def test_large_numeric_batch_rebases_stats_after_ring_wrap(self):
        values = np.linspace(-2.0, 3.0, 65_540, dtype=np.float64)
        buffer = MultiChannelBuffer(4096)

        buffer.append_values("CH", values)

        retained = values[-4096:]
        current, minimum, maximum, average = buffer.stats("CH")
        self.assertEqual(current, retained[-1])
        self.assertEqual(minimum, retained.min())
        self.assertEqual(maximum, retained.max())
        self.assertAlmostEqual(average, float(retained.mean()), places=12)


class RingBufferRollingStatsTests(unittest.TestCase):
    def test_stats_match_reference_before_and_at_capacity(self):
        buffer = MultiChannelBuffer(4)
        for value in (1.0, -2.0, 7.0):
            buffer.append(SampleFrame({"CH": value}))
        self.assertEqual(buffer.stats("CH"), (7.0, -2.0, 7.0, 2.0))
        buffer.append(SampleFrame({"CH": 5.0}))
        self.assertEqual(buffer.stats("CH"), (5.0, -2.0, 7.0, 2.75))

    def test_stats_follow_overwrite_and_sparse_channel_samples(self):
        buffer = MultiChannelBuffer(3)
        buffer.append(SampleFrame({"CH1": 1.0, "CH2": 10.0}))
        buffer.append(SampleFrame({"CH1": 2.0}))
        buffer.append(SampleFrame({"CH1": -4.0, "CH2": 30.0}))
        buffer.append(SampleFrame({"CH1": 8.0}))
        self.assertEqual(buffer.stats("CH1"), (8.0, -4.0, 8.0, 2.0))
        self.assertEqual(buffer.stats("CH2"), (30.0, 10.0, 30.0, 20.0))

    def test_stats_read_does_not_copy_channel_arrays(self):
        buffer = MultiChannelBuffer(4)
        buffer.append(SampleFrame({"CH": 2.0}))
        buffer.append(SampleFrame({"CH": 6.0}))
        channel = buffer._channels["CH"]
        with patch.object(channel, "arrays", wraps=channel.arrays) as arrays:
            self.assertEqual(buffer.stats("CH"), (6.0, 2.0, 6.0, 4.0))
            arrays.assert_not_called()

    def test_stats_match_numpy_nonfinite_semantics(self):
        buffer = MultiChannelBuffer(4)
        for value in (2.5, math.inf, -math.inf):
            buffer.append(SampleFrame({"CH": value}))
        with np.errstate(invalid="ignore"):
            current, minimum, maximum, average = buffer.stats("CH")
        self.assertEqual(current, -math.inf)
        self.assertEqual(minimum, -math.inf)
        self.assertEqual(maximum, math.inf)
        self.assertTrue(math.isnan(average))
        buffer.append(SampleFrame({"CH": math.nan}))
        with np.errstate(invalid="ignore"):
            nan_stats = buffer.stats("CH")
        self.assertTrue(all(math.isnan(value) for value in nan_stats))

    def test_single_infinity_is_valid_for_both_extrema(self):
        positive = MultiChannelBuffer(1)
        positive.append(SampleFrame({"CH": math.inf}))
        self.assertEqual(positive.stats("CH"), (math.inf, math.inf, math.inf, math.inf))
        negative = MultiChannelBuffer(1)
        negative.append(SampleFrame({"CH": -math.inf}))
        self.assertEqual(negative.stats("CH"), (-math.inf, -math.inf, -math.inf, -math.inf))

    def test_stats_match_reference_across_sparse_multiple_wraps(self):
        buffer = MultiChannelBuffer(7)
        retained = []
        for index in range(100):
            if index % 3:
                value = math.sin(index)
                retained.append(value)
                retained = retained[-7:]
                frame = SampleFrame({"CH": value})
            else:
                frame = SampleFrame({"OTHER": float(index)})
            buffer.append(frame)
        current, minimum, maximum, average = buffer.stats("CH")
        self.assertEqual(current, retained[-1])
        self.assertEqual(minimum, min(retained))
        self.assertEqual(maximum, max(retained))
        self.assertAlmostEqual(average, sum(retained) / len(retained), places=12)


class RingBufferWindowTests(unittest.TestCase):
    def _window_snapshot(self, buffer, start_index, end_index, max_points=100):
        self.assertTrue(callable(getattr(buffer, "window_snapshot", None)))
        return buffer.window_snapshot(start_index, end_index, max_points)

    def test_window_snapshot_excludes_samples_outside_range_after_wrap(self):
        buffer = MultiChannelBuffer(5)
        for value in range(8):
            buffer.append(SampleFrame({"CH": float(value)}))

        x, y = self._window_snapshot(buffer, 4, 6)["CH"]

        np.testing.assert_array_equal(x, [4, 5, 6])
        np.testing.assert_array_equal(y, [4.0, 5.0, 6.0])

    def test_sparse_and_empty_channel_windows_keep_global_indices(self):
        buffer = MultiChannelBuffer(8)
        buffer.append(SampleFrame({"CH": 1.0}))
        buffer.append(SampleFrame({"OTHER": 9.0}))
        buffer.append(SampleFrame({"CH": 2.0}))

        snapshot = self._window_snapshot(buffer, 1, 2)
        x, y = snapshot["CH"]
        empty_x, empty_y = self._window_snapshot(buffer, 5, 8)["CH"]

        np.testing.assert_array_equal(x, [2])
        np.testing.assert_array_equal(y, [2.0])
        self.assertEqual((len(empty_x), len(empty_y)), (0, 0))

    def test_window_snapshot_does_not_copy_full_channel_arrays(self):
        buffer = MultiChannelBuffer(10)
        for value in range(10):
            buffer.append(SampleFrame({"CH": float(value)}))
        channel = buffer._channels["CH"]
        with patch.object(channel, "arrays", wraps=channel.arrays) as arrays:
            x, y = self._window_snapshot(buffer, 3, 5)["CH"]
            arrays.assert_not_called()
        np.testing.assert_array_equal(x, [3, 4, 5])
        np.testing.assert_array_equal(y, [3.0, 4.0, 5.0])

    def test_window_snapshot_with_reversed_bounds_is_empty(self):
        buffer = MultiChannelBuffer(5)
        buffer.append(SampleFrame({"CH": 1.0}))
        x, y = self._window_snapshot(buffer, 4, 3)["CH"]
        self.assertEqual((len(x), len(y)), (0, 0))


if __name__ == "__main__":
    unittest.main()
