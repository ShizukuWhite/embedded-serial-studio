import importlib
import unittest

import numpy as np


class PlotDecimationTests(unittest.TestCase):
    def _decimator(self):
        module = importlib.import_module("embedded_serial_studio.plot.decimation")
        self.assertTrue(callable(getattr(module, "minmax_decimate", None)))
        return module.minmax_decimate

    def test_minmax_envelope_preserves_spikes_in_original_order(self):
        indices = np.arange(100, dtype=np.int64)
        values = np.zeros(100, dtype=np.float64)
        values[43] = 9.0
        values[44] = -7.0

        out_x, out_y = self._decimator()(indices, values, max_points=10)

        self.assertIn(43, out_x)
        self.assertIn(44, out_x)
        self.assertLessEqual(len(out_x), 10)
        self.assertTrue(np.all(np.diff(out_x) >= 0))
        self.assertEqual(out_y[np.flatnonzero(out_x == 43)[0]], 9.0)
        self.assertEqual(out_y[np.flatnonzero(out_x == 44)[0]], -7.0)

    def test_digital_transition_samples_survive_one_bucket(self):
        indices = np.arange(32, dtype=np.int64)
        values = np.zeros(32, dtype=np.float64)
        values[15] = 1.0

        out_x, out_y = self._decimator()(indices, values, max_points=4)

        self.assertEqual(set(out_y.tolist()), {0.0, 1.0})
        self.assertTrue(np.all(np.diff(out_x) >= 0))
        selected = np.isin(out_x, [0, 15, 31])
        np.testing.assert_array_equal(out_x[selected], [0, 15, 31])
        np.testing.assert_array_equal(out_y[selected], [0.0, 1.0, 0.0])

    def test_nonfinite_bucket_inserts_documented_gap(self):
        indices = np.arange(9, dtype=np.int64)
        values = np.zeros(9, dtype=np.float64)
        values[4] = np.nan

        out_x, out_y = self._decimator()(indices, values, max_points=4)

        self.assertTrue(np.isnan(out_y).any())
        self.assertLessEqual(len(out_y), 5)
        self.assertEqual(len(out_x), len(out_y))

    def test_short_input_is_returned_exactly_without_aliasing(self):
        indices = np.array([7, 9, 12], dtype=np.int64)
        values = np.array([1.0, np.nan, -2.0], dtype=np.float64)

        out_x, out_y = self._decimator()(indices, values, max_points=4)

        np.testing.assert_array_equal(out_x, indices)
        np.testing.assert_equal(out_y, values)
        self.assertIsNot(out_x, indices)
        self.assertIsNot(out_y, values)

    def test_point_budget_must_fit_one_envelope_bucket(self):
        indices = np.arange(8, dtype=np.int64)
        values = np.zeros(8, dtype=np.float64)
        with self.assertRaises(ValueError):
            self._decimator()(indices, values, max_points=3)


if __name__ == "__main__":
    unittest.main()
