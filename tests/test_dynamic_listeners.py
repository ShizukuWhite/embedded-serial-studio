import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication

from embedded_serial_studio.config import AppSettings
from embedded_serial_studio.serial_comm import SerialConfig
from embedded_serial_studio.ui.main_window import MainWindow


class DynamicListenerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_starts_without_fixed_a_b_and_keeps_stable_sources_after_removal(self):
        config_manager = Mock()
        config_manager.load.return_value = AppSettings()
        managers = []

        def make_manager():
            manager = Mock()
            manager.is_connected = False
            manager.port = ""
            managers.append(manager)
            return manager

        with patch("embedded_serial_studio.ui.main_window.SerialManager") as manager_class:
            manager_class.side_effect = make_manager
            manager_class.scan_ports.return_value = []
            window = MainWindow(config_manager)
            self.addCleanup(window.close)

            self.assertEqual(window.connection_tabs.count(), 0)
            self.assertEqual(window.terminal.send_target_combo.count(), 0)

            window.add_port_button.click()
            slots = [0] + [window._add_listener(SerialConfig(f"COM{index}")) for index in range(2, 5)]
            self.assertEqual(slots, [0, 1, 2, 3])
            self.assertEqual(window.connection_tabs.count(), 4)
            self.assertEqual(
                [window.connection_tabs.tabText(index) for index in range(4)],
                ["Port 1", "Port 2", "Port 3", "Port 4"],
            )
            self.assertEqual(
                [window.terminal.send_target_combo.itemData(index) for index in range(4)],
                [0, 1, 2, 3],
            )

            manager_class.scan_ports.reset_mock()
            window._poll_all_ports()
            manager_class.scan_ports.assert_called_once_with()
            for manager in managers:
                manager.update_available_ports.assert_called_once_with([])

            window._remove_listener(1)
            next_slot = window._add_listener(SerialConfig("COM5"))
            self.assertEqual(next_slot, 4)
            self.assertEqual(window._active_listener_slots(), (0, 2, 3, 4))
            self.assertEqual(
                [window.connection_tabs.tabText(index) for index in range(4)],
                ["Port 1", "Port 3", "Port 4", "Port 5"],
            )
            self.assertEqual(
                [window.terminal_emulator.input_source_combo.itemData(index)
                 for index in range(window.terminal_emulator.input_source_combo.count())],
                [0, 2, 3, 4],
            )
            self.assertIsNone(window.serial_managers[1])
            managers[1].shutdown.assert_called_once_with(timeout_ms=1000)

    def test_next_number_follows_highest_remaining_listener(self):
        window = SimpleNamespace(
            _active_slots=[0, 2, 3],
            _port_numbers=[1, None, 3, 4],
        )
        window._active_listener_slots = lambda: tuple(window._active_slots)
        self.assertEqual(MainWindow._next_port_number(window), 5)

        window._active_slots = [0, 1]
        window._port_numbers = [1, 2, None, None]
        self.assertEqual(MainWindow._next_port_number(window), 3)

    def test_added_listener_inherits_language_and_keeps_serial_values_untranslated(self):
        config_manager = Mock()
        config_manager.load.return_value = AppSettings(language="zh_CN")

        def make_manager():
            manager = Mock()
            manager.is_connected = False
            manager.port = ""
            return manager

        with patch("embedded_serial_studio.ui.main_window.SerialManager") as manager_class:
            manager_class.side_effect = make_manager
            manager_class.scan_ports.return_value = []
            window = MainWindow(config_manager)
            self.addCleanup(window.close)

            slot = window._add_listener(SerialConfig("COM1", parity="Odd", flow_control="RTS/CTS"))
            panel = window.serial_panels[slot]
            self.assertEqual(window.connection_tabs.tabText(0), "串口 1")
            self.assertEqual(panel.parity_combo.itemText(1), "奇校验")
            self.assertEqual(panel.flow_combo.itemText(1), "RTS/CTS 硬件流控")
            self.assertEqual(panel.parity_combo.currentData(), "Odd")
            self.assertEqual(panel.flow_combo.currentData(), "RTS/CTS")
            self.assertEqual(panel.config().parity, "Odd")
            self.assertEqual(panel.config().flow_control, "RTS/CTS")

            window.translator.set_language("en")
            self.assertEqual(window.connection_tabs.tabText(0), "Port 1")
            self.assertEqual(panel.parity_combo.itemText(1), "Odd")
            self.assertEqual(panel.flow_combo.itemText(1), "RTS/CTS")

    def test_startup_drops_empty_and_duplicate_saved_listener_entries(self):
        config_manager = Mock()
        config_manager.load.return_value = AppSettings.from_dict({"serial_ports": [
            {"serial": SerialConfig("COM9").to_dict(), "number": 1},
            {"serial": SerialConfig("COM9").to_dict(), "number": 2},
            {"serial": SerialConfig("").to_dict(), "number": 3},
        ]})

        def make_manager():
            manager = Mock()
            manager.is_connected = False
            manager.port = ""
            return manager

        with patch("embedded_serial_studio.ui.main_window.SerialManager") as manager_class:
            manager_class.side_effect = make_manager
            manager_class.scan_ports.return_value = []
            window = MainWindow(config_manager)
            self.addCleanup(window.close)
            self.assertEqual(window.connection_tabs.count(), 1)
            self.assertEqual(window.connection_tabs.tabText(0), "Port 1")

    def test_reconnecting_listener_remains_editable_and_can_be_removed(self):
        config_manager = Mock()
        config_manager.load.return_value = AppSettings(language="zh_CN")
        manager = Mock()
        manager.is_connected = False
        manager.port = "COM9"
        manager.reconnect_port = "COM9"
        with patch("embedded_serial_studio.ui.main_window.SerialManager") as manager_class:
            manager_class.return_value = manager
            manager_class.scan_ports.return_value = []
            window = MainWindow(config_manager)
            self.addCleanup(window.close)
            slot = window._add_listener(SerialConfig("COM9"), auto_reconnect=True)
            panel = window.serial_panels[slot]
            window._reconnect_scheduled(1000, slot)
            for control in (panel.port_combo, panel.baud_combo, panel.data_combo,
                            panel.stop_combo, panel.parity_combo, panel.flow_combo,
                            panel.refresh_button, panel.open_button):
                self.assertTrue(control.isEnabled())
            self.assertEqual(panel.state_label.text(), "正在自动重连 — COM9")
            window._remove_listener(slot)
            self.assertEqual(window.connection_tabs.count(), 0)
            manager.shutdown.assert_called_once_with(timeout_ms=1000)

    def test_data_plot_language_switch_preserves_samples_and_saved_values(self):
        config_manager = Mock()
        settings = AppSettings(language="zh_CN", plot_parser="Digital 0/1",
                               plot_signal_mode="Digital", plot_x_mode="Sample")
        config_manager.load.return_value = settings
        with patch("embedded_serial_studio.ui.main_window.SerialManager") as manager_class:
            manager_class.scan_ports.return_value = []
            window = MainWindow(config_manager)
            self.addCleanup(window.close)
            plot = window.oscilloscope
            self.assertEqual(window.tabs.tabText(4), "数据绘图")
            self.assertEqual(plot.parser_combo.currentText(), "数字 0/1")
            self.assertIn("时间轴按采样率估算", plot.time_note.text())
            plot.feed(b"\x00\x01")
            self.assertEqual(plot.buffer.sample_index, 2)
            window.translator.set_language("en")
            self.assertEqual(window.tabs.tabText(4), "Data Plot")
            self.assertEqual(plot.buffer.sample_index, 2)
            window.translator.set_language("zh_CN")
            saved = window._collect_settings()
            self.assertEqual(saved.plot_parser, "Digital 0/1")
            self.assertEqual(saved.plot_signal_mode, "Digital")
            self.assertEqual(saved.plot_x_mode, "Sample")
            self.assertEqual(plot.buffer.sample_index, 2)
            window._apply_settings(settings)
            self.assertEqual(plot.parser_combo.currentData(), "Digital 0/1")
            self.assertEqual(plot.signal_mode.currentData(), "Digital")
            self.assertEqual(plot.x_mode.currentData(), "Sample")


if __name__ == "__main__":
    unittest.main()
