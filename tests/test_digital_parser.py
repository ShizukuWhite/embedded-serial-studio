import unittest

from embedded_serial_studio.protocol import DigitalBitParser


class DigitalBitParserTests(unittest.TestCase):
    def test_bulk_values_preserve_raw_and_ascii_order(self):
        import numpy as np

        values = DigitalBitParser().feed_values(b"\x00,1\xff\x01 0")

        np.testing.assert_array_equal(values, [0.0, 1.0, 1.0, 0.0])

    def test_accepts_raw_zero_one_bytes(self):
        frames = DigitalBitParser().feed(b"\x00\x01\x01\x00")
        self.assertEqual([frame.values["D0"] for frame in frames], [0.0, 1.0, 1.0, 0.0])

    def test_accepts_ascii_bits_and_ignores_formatting(self):
        frames = DigitalBitParser().feed(b"0, 1\r\n0;1")
        self.assertEqual([frame.values["D0"] for frame in frames], [0.0, 1.0, 0.0, 1.0])

    def test_ignores_unrecognised_bytes(self):
        self.assertEqual(DigitalBitParser().feed(b"abc\xff"), [])


if __name__ == "__main__":
    unittest.main()
