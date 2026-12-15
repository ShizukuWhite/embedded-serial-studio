from datetime import datetime
import json
from pathlib import Path
import unittest

import embedded_serial_studio.logging_service as logging_service
from embedded_serial_studio.models import MessageDirection, SerialMessage


class LogFormatTests(unittest.TestCase):
    def api(self):
        for name in ("LogFormat", "format_for_path", "serialize_message"):
            self.assertTrue(hasattr(logging_service, name), f"logging_service.{name} is required")
        return (logging_service.LogFormat, logging_service.format_for_path,
                logging_service.serialize_message)

    def test_text_format_keeps_legacy_escape_output(self):
        log_format, _format_for_path, serialize = self.api()
        message = SerialMessage(datetime(2026, 1, 2, 3, 4, 5, 678000),
                                MessageDirection.RX, b"A\r\n", "COM9", "A\r\n")
        self.assertEqual(serialize(message, log_format.TEXT),
                         "2026-01-02 03:04:05.678 [COM9] RX A\\r\\n")

    def test_jsonl_hex_round_trips_binary_and_retains_metadata(self):
        log_format, _format_for_path, serialize = self.api()
        raw = b"\x00\xff\r\n\\\""
        message = SerialMessage(datetime(2026, 1, 2, 3, 4, 5, 678000),
                                MessageDirection.RX, raw, "COM9", "\x00\ufffd\r\n")
        record = json.loads(serialize(message, log_format.RAW_JSONL))
        self.assertEqual(bytes.fromhex(record["raw_hex"]), raw)
        self.assertEqual(record["direction"], "RX")
        self.assertEqual(record["port"], "COM9")
        self.assertEqual(record["decoded_text"], "\x00\ufffd\r\n")

    def test_jsonl_preserves_tx_direction_and_empty_decoded_text(self):
        log_format, _format_for_path, serialize = self.api()
        message = SerialMessage(datetime(2026, 1, 2), MessageDirection.TX,
                                b"\xff", "COM9", "")
        record = json.loads(serialize(message, log_format.RAW_JSONL))
        self.assertEqual(record["direction"], "TX")
        self.assertEqual(bytes.fromhex(record["raw_hex"]), b"\xff")
        self.assertEqual(record["decoded_text"], "")

    def test_jsonl_empty_payload_distinguishes_empty_text_from_missing_text(self):
        log_format, _format_for_path, serialize = self.api()
        message = SerialMessage(datetime(2026, 1, 2), MessageDirection.TX, b"", "COM9", "")
        record = json.loads(serialize(message, log_format.RAW_JSONL))
        self.assertEqual(record["raw_hex"], "")
        self.assertEqual(record["decoded_text"], "")
        missing_text = SerialMessage(datetime(2026, 1, 2), MessageDirection.RX,
                                     b"", "COM9", None)
        missing_record = json.loads(serialize(missing_text, log_format.RAW_JSONL))
        self.assertNotIn("decoded_text", missing_record)

    def test_path_suffix_selects_jsonl_case_insensitively(self):
        _log_format, format_for_path, _serialize = self.api()
        self.assertIs(format_for_path(Path("capture.JSONL")), logging_service.LogFormat.RAW_JSONL)
        self.assertIs(format_for_path(Path("capture.txt")), logging_service.LogFormat.TEXT)


if __name__ == "__main__":
    unittest.main()
