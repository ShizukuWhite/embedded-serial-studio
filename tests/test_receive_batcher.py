from datetime import datetime
import unittest

from embedded_serial_studio.models import MessageDirection, SerialMessage


class ReceiveBatcherTests(unittest.TestCase):
    def _batcher_type(self):
        from embedded_serial_studio.ui.receive_batcher import ReceiveBatcher
        return ReceiveBatcher

    def test_threshold_drain_preserves_messages_and_resets_byte_count(self):
        now = datetime(2026, 1, 1)
        first = SerialMessage(now, MessageDirection.RX, b"AB", "COM9", "AB")
        second = SerialMessage(now, MessageDirection.TX, b"C", "COM9", "C")
        batcher = self._batcher_type()(max_batch_bytes=3)

        self.assertFalse(batcher.add(first))
        self.assertTrue(batcher.add(second))
        self.assertEqual(batcher.pending_bytes, 3)
        self.assertEqual(batcher.drain(), [first, second])
        self.assertEqual(batcher.pending_bytes, 0)

    def test_large_message_is_not_split_or_truncated(self):
        payload = bytes(range(256)) * 257
        message = SerialMessage(datetime(2026, 1, 1), MessageDirection.RX, payload)
        batcher = self._batcher_type()(max_batch_bytes=65_536)

        self.assertTrue(batcher.add(message))
        self.assertEqual(batcher.drain(), [message])

    def test_exact_threshold_triggers_drain_without_splitting(self):
        payload = bytes(range(256)) * 256
        message = SerialMessage(datetime(2026, 1, 1), MessageDirection.RX, payload)
        batcher = self._batcher_type()(max_batch_bytes=65_536)

        self.assertTrue(batcher.add(message))
        self.assertEqual(batcher.pending_bytes, 65_536)
        self.assertEqual(batcher.drain(), [message])

    def test_nonpositive_threshold_is_rejected(self):
        with self.assertRaises(ValueError):
            self._batcher_type()(max_batch_bytes=0)


if __name__ == "__main__":
    unittest.main()
