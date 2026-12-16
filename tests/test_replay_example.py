import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
from PySide6.QtWidgets import QApplication
from embedded_serial_studio.config import ConfigManager
from embedded_serial_studio.ui.main_window import MainWindow


class Example(unittest.TestCase):
    def test_replay(self):
        app=QApplication.instance() or QApplication([])
        with TemporaryDirectory() as root:
            window=MainWindow(ConfigManager(Path(root)))
            try:
                r=window.replay
                r.demo()
                r.elapsed=10
                for _ in range(100):
                    if r.stream is None:
                        break
                    r.tick()
                self.assertEqual(r.count,251)
                self.assertEqual(r.frames.total,5001)
                self.assertEqual(r.frames.errors,0)
                self.assertEqual(r.frames.rows[-1][0],4874)
                self.assertFalse(r.timer.isActive())
                self.assertEqual(window.counters.rx_bytes,0)
            finally:
                window.close()
