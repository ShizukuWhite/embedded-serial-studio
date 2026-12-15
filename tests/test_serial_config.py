import unittest

from embedded_serial_studio.serial_comm.serial_config import SerialConfig


class SerialConfigTests(unittest.TestCase):
    def test_valid_configuration(self):
        SerialConfig("COM1", 115200, 8, 1.0, "None", "None").validate()

    def test_invalid_baud(self):
        with self.assertRaises(ValueError):
            SerialConfig("COM1", 0).validate()

    def test_empty_port(self):
        with self.assertRaises(ValueError):
            SerialConfig("").validate()


if __name__ == "__main__":
    unittest.main()

