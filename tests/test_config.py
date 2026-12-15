import tempfile
import unittest
from pathlib import Path

from embedded_serial_studio.config import AppSettings, ConfigManager
from embedded_serial_studio.serial_comm.serial_config import SerialConfig
from embedded_serial_studio.sending import MultiSendCommand
from embedded_serial_studio.response import AutoResponseRule
from embedded_serial_studio.protocol import BinaryField, BinaryProtocolConfig


class ConfigTests(unittest.TestCase):
    def test_older_settings_without_second_port_keep_a_safe_default(self):
        settings = AppSettings.from_dict({"serial": {"port": "COM7"}, "schema_version": 8})
        self.assertEqual(settings.serial.port, "COM7")
        self.assertEqual(settings.serial_secondary.port, "")
        self.assertFalse(settings.auto_reconnect_secondary)
        self.assertEqual(len(settings.serial_ports), 1)
        self.assertEqual(settings.serial_ports[0]["serial"]["port"], "COM7")
        self.assertEqual(settings.to_dict()["schema_version"], 11)

    def test_profile_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = ConfigManager(Path(directory))
            expected = AppSettings(serial=SerialConfig("COM7", 921600),
                                   serial_secondary=SerialConfig("COM8", 9600), rx_encoding="GBK",
                                   multi_send=[MultiSendCommand("Reset", "AT+RST")],
                                   send_history=["AT", "AT+RST"],
                                   auto_response_rules=[AutoResponseRule(name="AT", match_pattern="AT", response="OK")],
                                   auto_response_enabled=True)
            expected.plot_parser = "Key=Value"; expected.plot_sample_rate = 2000; expected.plot_channels = {"CH1": {"enabled": True, "display_name": "ADC1"}}
            expected.plot_signal_mode = "Digital"; expected.plot_follow_latest = False
            expected.plot_zero_line = False; expected.plot_y_min = -2.5; expected.plot_y_max = 5.0
            expected.terminal_auto_scroll = False
            expected.ui_layout_version = 1
            expected.binary_protocol = BinaryProtocolConfig(header="A5 5A", fields=[BinaryField("ADC", "uint16", 0.001, 0)])
            expected.auto_reconnect = True
            expected.auto_reconnect_secondary = True
            expected.serial_ports = [
                {"serial": expected.serial.to_dict(), "auto_reconnect": True, "number": 1},
                {"serial": expected.serial_secondary.to_dict(), "auto_reconnect": True, "number": 2},
            ]
            expected.language = "zh_CN"
            path = Path(directory) / "profile.json"
            manager.save_profile(path, expected)
            actual = manager.load_profile(path)
            self.assertEqual(actual.serial, expected.serial)
            self.assertEqual(actual.serial_secondary, expected.serial_secondary)
            self.assertEqual(actual.rx_encoding, "GBK")
            self.assertEqual(actual.multi_send[0].name, "Reset")
            self.assertEqual(actual.send_history, ["AT", "AT+RST"])
            self.assertTrue(actual.auto_response_enabled)
            self.assertEqual(actual.auto_response_rules[0].response, "OK")
            self.assertEqual(actual.plot_parser, "Key=Value")
            self.assertEqual(actual.plot_channels["CH1"]["display_name"], "ADC1")
            self.assertEqual(actual.plot_signal_mode, "Digital")
            self.assertFalse(actual.plot_follow_latest)
            self.assertFalse(actual.plot_zero_line)
            self.assertEqual((actual.plot_y_min, actual.plot_y_max), (-2.5, 5.0))
            self.assertFalse(actual.terminal_auto_scroll)
            self.assertEqual(actual.ui_layout_version, 1)
            self.assertEqual(actual.binary_protocol.fields[0].scale, 0.001)
            self.assertTrue(actual.auto_reconnect)
            self.assertTrue(actual.auto_reconnect_secondary)
            self.assertEqual(actual.serial_ports, expected.serial_ports)
            self.assertEqual(actual.language, "zh_CN")

    def test_dynamic_listener_list_round_trips_more_than_two_ports(self):
        ports = [
            {"serial": SerialConfig(f"COM{index}", 9600 * index).to_dict(),
             "auto_reconnect": index % 2 == 0, "number": index}
            for index in range(1, 5)
        ]
        settings = AppSettings.from_dict({"serial_ports": ports, "schema_version": 11})
        self.assertEqual(settings.serial_ports, ports)
        self.assertEqual(AppSettings.from_dict(settings.to_dict()).serial_ports, ports)

    def test_empty_and_duplicate_saved_listeners_are_removed_without_renumbering(self):
        settings = AppSettings.from_dict({"serial_ports": [
            {"serial": SerialConfig("COM1").to_dict(), "number": 1},
            {"serial": SerialConfig("COM2").to_dict(), "number": 2},
            {"serial": SerialConfig("com2").to_dict(), "number": 3},
            {"serial": SerialConfig("").to_dict(), "number": 4},
            {"serial": SerialConfig("COM3").to_dict(), "number": 5},
        ]})
        self.assertEqual(
            [(item["serial"]["port"], item["number"]) for item in settings.serial_ports],
            [("COM1", 1), ("COM2", 2), ("COM3", 5)],
        )

    def test_invalid_settings_fall_back(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = ConfigManager(Path(directory))
            manager.path.write_text("not json", encoding="utf-8")
            self.assertEqual(manager.load().serial.baudrate, 115200)


if __name__ == "__main__":
    unittest.main()
