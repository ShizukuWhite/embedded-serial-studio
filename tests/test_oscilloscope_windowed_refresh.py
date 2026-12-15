import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QApplication

from embedded_serial_studio.protocol import SampleFrame
from embedded_serial_studio.ui.oscilloscope_widget import OscilloscopeWidget


class OscilloscopeWindowedRefreshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_widget(self, capacity=1000):
        widget = OscilloscopeWidget(capacity)
        widget.resize(900, 600)
        widget.show()
        self.app.processEvents()
        self.addCleanup(widget.close)
        self.addCleanup(widget.deleteLater)
        return widget

    @staticmethod
    def append_values(widget, name, values):
        for value in values:
            widget.buffer.append(SampleFrame({name: float(value)}))

    def test_refresh_requests_pixel_bounded_window(self):
        widget = self.make_widget(capacity=10_000)
        self.append_values(widget, "CH", range(5_000))
        original = widget.buffer.window_snapshot

        with patch.object(widget.buffer, "window_snapshot", wraps=original) as snapshot:
            widget.refresh()

        snapshot.assert_called_once()
        render_budget = max(10, widget.plot.viewport().width() * 3 // 4)
        self.assertEqual(snapshot.call_args.args[2],
                         max(4, render_budget * 4 // 5))
        x, y = widget._curves["CH"].getData()
        self.assertLessEqual(len(x), render_budget)
        self.assertEqual(len(x), len(y))

    def test_visible_spike_is_plotted_but_stats_use_full_ring(self):
        widget = self.make_widget(capacity=1000)
        widget.x_mode.setCurrentText("Sample")
        values = np.zeros(300, dtype=np.float64)
        values[137] = 9.0
        self.append_values(widget, "CH", values)

        widget.refresh()

        x, y = widget._curves["CH"].getData()
        self.assertIn(137, x)
        self.assertIn(9.0, y)
        current, minimum, maximum, average = widget.buffer.stats("CH")
        self.assertEqual(widget._controls["CH"][2].text(),
                         f"Now {current:.6g}  Min {minimum:.6g}\nMax {maximum:.6g}  Avg {average:.6g}")

    def test_empty_window_clears_curve_without_losing_stats(self):
        widget = self.make_widget(capacity=500)
        widget.sample_rate.setValue(100)
        widget.time_window.setCurrentText("1")
        self.append_values(widget, "CH", [1, 4, -2])
        widget.refresh()

        for _ in range(120):
            widget.buffer.append(SampleFrame({"OTHER": 0.0}))
        widget.refresh()

        x, y = widget._curves["CH"].getData()
        self.assertTrue(x is None or len(x) == 0)
        self.assertTrue(y is None or len(y) == 0)
        current, minimum, maximum, average = widget.buffer.stats("CH")
        self.assertIn(f"Now {current:.6g}  Min {minimum:.6g}", widget._controls["CH"][2].text())
        self.assertEqual((current, minimum, maximum, average), ( -2.0, -2.0, 4.0, 1.0))

    def test_digital_refresh_keeps_transition_order(self):
        widget = self.make_widget(capacity=100)
        widget.signal_mode.setCurrentText("Digital")
        widget.x_mode.setCurrentText("Sample")
        values = np.zeros(32, dtype=np.float64)
        values[15] = 1.0
        self.append_values(widget, "BIT0", values)

        widget.refresh()

        x, y = widget._curves["BIT0"].getData()
        self.assertTrue(np.all(np.diff(x) >= 0))
        self.assertEqual(set(y.tolist()), {0.0, 1.0})
        self.assertTrue(np.any((x == 15) & (y == 1.0)))
        self.assertTrue(np.any((x == 31) & (y == 0.0)))

    def test_digital_staircase_points_stay_within_render_budget(self):
        widget = self.make_widget(capacity=10_000)
        widget.signal_mode.setCurrentText("Digital")
        widget.x_mode.setCurrentText("Sample")
        values = np.resize(np.array([0.0, 1.0, 0.0, np.nan]), 5_000)
        self.append_values(widget, "BIT0", values)

        widget.refresh()

        x, y = widget._curves["BIT0"].getData()
        render_budget = max(10, widget.plot.viewport().width() * 3 // 4)
        self.assertEqual(len(x), len(y))
        self.assertLessEqual(len(x), render_budget)

    def test_analog_gap_markers_stay_within_render_budget(self):
        widget = self.make_widget(capacity=10_000)
        widget.x_mode.setCurrentText("Sample")
        values = np.resize(np.array([0.0, np.nan, 10.0, 5.0]), 10_000)
        self.append_values(widget, "CH", values)

        widget.refresh()

        x, y = widget._curves["CH"].getData()
        render_budget = max(10, widget.plot.viewport().width() * 3 // 4)
        self.assertEqual(len(x), len(y))
        self.assertLessEqual(len(x), render_budget)


if __name__ == "__main__":
    unittest.main()
