import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication

from embedded_serial_studio.config import AppSettings
from embedded_serial_studio.serial_comm import SerialConfig
from embedded_serial_studio.serial_comm.serial_manager import PortInfo
from embedded_serial_studio.ui.main_window import MainWindow
from embedded_serial_studio.ui.serial_panel import SerialPanel


class PortAvailabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_missing_port_is_not_in_list_and_returns_when_detected(self):
        panel = SerialPanel()
        self.addCleanup(panel.close)
        panel.set_ports([])
        panel.apply_config(SerialConfig("COM9", baudrate=9600))
        self.assertEqual(panel.port_combo.count(), 0)
        self.assertEqual(panel.port_combo.placeholderText(), "No ports detected")
        self.assertEqual(panel.config().port, "")
        self.assertEqual(panel.stored_config().port, "COM9")
        with self.assertRaises(ValueError):
            panel.config().validate()

        panel.set_ports([PortInfo("COM10", "other")])
        self.assertEqual(panel.port_combo.count(), 1)
        self.assertEqual(panel.port_combo.currentIndex(), -1)
        self.assertEqual(panel.port_combo.itemData(0), "COM10")
        self.assertEqual(panel.preferred_port, "COM9")
        panel.set_ports([PortInfo("COM10", "other"), PortInfo("COM9", "device")])
        self.assertEqual(panel.port_combo.currentData(), "COM9")
        self.assertEqual(panel.config().baudrate, 9600)

    def test_user_selection_replaces_preference_and_missing_port_is_removed(self):
        panel = SerialPanel()
        self.addCleanup(panel.close)
        ports = [PortInfo("COM9", ""), PortInfo("COM10", "")]
        panel.set_ports(ports)
        panel.port_combo.setCurrentIndex(panel.port_combo.findData("COM10"))
        panel.set_ports([ports[0]])
        self.assertEqual(panel.port_combo.currentIndex(), -1)
        self.assertEqual(panel.preferred_port, "COM10")
        self.assertEqual(panel.port_combo.findData("COM10"), -1)
        panel.set_ports(ports)
        self.assertEqual(panel.port_combo.currentData(), "COM10")

    def test_missing_saved_port_stays_remembered_without_fake_list_entry(self):
        config = Mock()
        config.load.return_value = AppSettings(language="zh_CN")
        manager = Mock()
        manager.is_connected = False
        manager.port = ""
        with patch("embedded_serial_studio.ui.main_window.SerialManager") as serial_class:
            serial_class.return_value = manager
            serial_class.scan_ports.return_value = []
            window = MainWindow(config)
            self.addCleanup(window.close)
            slot = window._add_listener(SerialConfig("COM9", baudrate=9600), auto_reconnect=True)
            panel = window.serial_panels[slot]
            self.assertEqual(panel.port_combo.count(), 0)
            self.assertEqual(panel.port_combo.placeholderText(), "未检测到串口")
            self.assertEqual(window._collect_settings().serial_ports[0]["serial"]["port"], "COM9")
            window._ports_changed([PortInfo("COM9", "device")])
            self.assertEqual(panel.port_combo.currentData(), "COM9")
            window._ports_changed([])
            self.assertEqual(panel.port_combo.count(), 0)
            self.assertEqual(panel.stored_config().port, "COM9")


if __name__ == "__main__":
    unittest.main()
