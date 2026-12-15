import csv
import tempfile
import unittest
from pathlib import Path

import numpy as np

from embedded_serial_studio.plot.csv_exporter import export_snapshot


class CsvExportTests(unittest.TestCase):
    def test_aligned_sparse_channels(self):
        snapshot = {"CH1": (np.array([0, 1]), np.array([1.0, 2.0])), "CH2": (np.array([1]), np.array([9.0]))}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "samples.csv"; export_snapshot(path, snapshot, 1000)
            with path.open(newline="", encoding="utf-8") as handle: rows = list(csv.reader(handle))
        self.assertEqual(rows[0], ["Sample", "Time", "CH1", "CH2"])
        self.assertEqual(rows[1], ["0", "0.000000000", "1.0", ""])
        self.assertEqual(rows[2], ["1", "0.001000000", "2.0", "9.0"])


if __name__ == "__main__":
    unittest.main()

