import unittest

from embedded_serial_studio.encoding import EncodingError
from embedded_serial_studio.sending import PayloadBuilder, SendHistory


class PayloadBuilderTests(unittest.TestCase):
    def test_text_and_crlf(self):
        self.assertEqual(PayloadBuilder.build("AT", False, "CRLF"), b"AT\r\n")

    def test_hex_ignores_line_ending(self):
        self.assertEqual(PayloadBuilder.build("AA 55", True, "CRLF"), b"\xaa\x55")

    def test_empty_rejected(self):
        with self.assertRaises(EncodingError):
            PayloadBuilder.build("", False, "No Ending")


class SendHistoryTests(unittest.TestCase):
    def test_navigation_restores_draft(self):
        history = SendHistory(["AT", "AT+RST"])
        self.assertEqual(history.previous("draft"), "AT+RST")
        self.assertEqual(history.previous(), "AT")
        self.assertEqual(history.next(), "AT+RST")
        self.assertEqual(history.next(), "draft")

    def test_consecutive_duplicates_are_suppressed(self):
        history = SendHistory()
        history.add("AT"); history.add("AT")
        self.assertEqual(history.entries, ["AT"])


if __name__ == "__main__":
    unittest.main()

