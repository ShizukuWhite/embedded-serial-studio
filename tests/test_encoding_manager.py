import unittest

from embedded_serial_studio.encoding import EncodingError, EncodingManager


class EncodingManagerTests(unittest.TestCase):
    def test_supported_encoding_round_trip(self):
        raw = EncodingManager.encode("串口", "GBK")
        self.assertEqual(EncodingManager.decode(raw, "GBK"), "串口")

    def test_replace_invalid_bytes(self):
        self.assertIn("�", EncodingManager.decode(b"\xff", "UTF-8", "replace"))

    def test_hex_whitespace_and_case(self):
        self.assertEqual(EncodingManager.parse_hex("aa 55\n01 FF"), b"\xaa\x55\x01\xff")

    def test_invalid_hex(self):
        with self.assertRaises(EncodingError):
            EncodingManager.parse_hex("AA 5X")


if __name__ == "__main__":
    unittest.main()

