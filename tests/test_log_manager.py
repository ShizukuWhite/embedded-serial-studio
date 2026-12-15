from datetime import datetime
import inspect
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from PySide6.QtCore import QCoreApplication

from embedded_serial_studio.logging_service.log_manager import LogManager
from embedded_serial_studio.models import MessageDirection, SerialMessage


def make_message(raw):
    return SerialMessage(datetime(2026, 1, 2), MessageDirection.RX, raw, "COM9", None)


class EventGatedTextHandle:
    def __init__(self, entered, release):
        self.entered, self.release, self.contents = entered, release, []

    def write(self, text):
        self.entered.set()
        if not self.release.wait(2):
            raise OSError("test writer timed out")
        self.contents.append(text)
        return len(text)

    def flush(self):
        pass

    def close(self):
        pass


class FailingTextHandle:
    def write(self, text):
        raise OSError("simulated disk full")

    def flush(self):
        pass

    def close(self):
        pass


class LogManagerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def make_logger(self, **kwargs):
        accepted = inspect.signature(LogManager.__init__).parameters
        missing = [name for name in kwargs if name not in accepted]
        self.assertEqual(missing, [], f"LogManager constructor options missing: {missing}")
        return LogManager(**kwargs)

    def wait_for_event(self, event, timeout):
        deadline = time.monotonic() + timeout
        while not event.is_set() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.005)
        self.app.processEvents()
        return event.is_set()

    @staticmethod
    def cleanup_logger(logger):
        if hasattr(logger, "shutdown"):
            logger.shutdown(timeout_ms=2000)
        else:
            logger.stop()

    def test_stop_drains_accepted_records_and_closes_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "capture.jsonl"
            logger = LogManager()
            try:
                logger.start(path)
                self.assertTrue(logger.write(make_message(b"\x00\xff")))
                self.assertTrue(logger.stop(wait=True, timeout_ms=2000))
                self.assertTrue(logger.shutdown(timeout_ms=2000))
                record = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
                self.assertEqual(bytes.fromhex(record["raw_hex"]), b"\x00\xff")
            finally:
                self.cleanup_logger(logger)

    def test_jsonl_retains_rx_tx_read_block_boundaries_and_order(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ordered.jsonl"
            logger = LogManager()
            try:
                logger.start(path)
                for direction, payload in ((MessageDirection.RX, b"\x00"),
                                           (MessageDirection.TX, b"\xff"),
                                           (MessageDirection.RX, b"ab")):
                    self.assertTrue(logger.write(SerialMessage(
                        datetime(2026, 1, 2), direction, payload, "COM9", None)))
                self.assertTrue(logger.stop(wait=True, timeout_ms=2000))
                self.assertTrue(logger.shutdown(timeout_ms=2000))
                records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
                self.assertEqual([(record["direction"], record["raw_hex"]) for record in records],
                                 [("RX", "00"), ("TX", "FF"), ("RX", "6162")])
            finally:
                self.cleanup_logger(logger)

    def test_text_file_includes_port_and_escaped_line_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.txt"
            logger = LogManager()
            try:
                logger.start(path)
                message = SerialMessage(datetime(2026, 1, 2, 3, 4, 5, 678000),
                                        MessageDirection.RX, b"A\r\n", "COM9", "A\r\n")
                self.assertTrue(logger.write(message))
                self.assertTrue(logger.stop(wait=True, timeout_ms=2000))
                self.assertTrue(logger.shutdown(timeout_ms=2000))
                self.assertEqual(path.read_bytes(), b"2026-01-02 03:04:05.678 [COM9] RX A\\r\\n\n")
            finally:
                self.cleanup_logger(logger)

    def test_restart_writes_each_session_to_its_own_file(self):
        with tempfile.TemporaryDirectory() as directory:
            first_path = Path(directory) / "first.txt"
            second_path = Path(directory) / "second.jsonl"
            logger = LogManager()
            try:
                logger.start(first_path)
                first_message = SerialMessage(datetime(2026, 1, 2), MessageDirection.RX,
                                              b"first", "COM9", "first")
                self.assertTrue(logger.write(first_message))
                self.assertTrue(logger.stop(wait=True, timeout_ms=2000))
                logger.start(second_path)
                self.assertTrue(logger.write(make_message(b"second")))
                self.assertTrue(logger.shutdown(timeout_ms=2000))
                self.assertIn("first", first_path.read_text(encoding="utf-8"))
                second_record = json.loads(second_path.read_text(encoding="utf-8").splitlines()[0])
                self.assertEqual(bytes.fromhex(second_record["raw_hex"]), b"second")
            finally:
                self.cleanup_logger(logger)

    def test_write_returns_while_fake_disk_is_blocked(self):
        entered, release = threading.Event(), threading.Event()
        handle = EventGatedTextHandle(entered, release)
        logger = self.make_logger(open_file=lambda _path: handle)
        try:
            logger.start(Path("blocked.txt"))
            self.assertTrue(logger.write(make_message(b"first")))
            self.assertTrue(entered.wait(1))
            started = time.perf_counter()
            self.assertTrue(logger.write(make_message(b"payload")))
            self.assertLess(time.perf_counter() - started, 0.1)
        finally:
            release.set()
            self.cleanup_logger(logger)

    def test_queue_limit_latches_failure_and_reports_it_once(self):
        entered, release = threading.Event(), threading.Event()
        handle = EventGatedTextHandle(entered, release)
        logger = self.make_logger(max_queue_bytes=4, open_file=lambda _path: handle)
        errors = []
        try:
            self.assertTrue(hasattr(logger, "error_occurred"), "LogManager.error_occurred is required")
            logger.error_occurred.connect(errors.append)
            logger.start(Path("limited.txt"))
            self.assertTrue(logger.write(make_message(b"1234")))
            self.assertTrue(entered.wait(1))
            self.assertFalse(logger.write(make_message(b"X")))
            self.assertEqual(logger.rejected_counts, (1, 1))
            self.assertFalse(logger.write(make_message(b"Y")))
            self.assertEqual(errors, ["queue_full"])
            self.assertEqual(logger.rejected_counts, (2, 2))
            self.assertIsNone(logger.path)
        finally:
            release.set()
            self.cleanup_logger(logger)

    def test_queue_rejection_makes_waiting_stop_and_shutdown_fail(self):
        entered, release = threading.Event(), threading.Event()
        handle = EventGatedTextHandle(entered, release)
        logger = self.make_logger(max_queue_bytes=4, open_file=lambda _path: handle)
        try:
            logger.start(Path("overloaded.txt"))
            self.assertTrue(logger.write(make_message(b"1234")))
            self.assertTrue(entered.wait(1))
            self.assertFalse(logger.write(make_message(b"X")))
            release.set()

            self.assertFalse(logger.stop(wait=True, timeout_ms=2000))
            self.assertFalse(logger.shutdown(timeout_ms=2000))
        finally:
            release.set()
            self.cleanup_logger(logger)

    def test_failed_earlier_session_is_not_forgotten_after_restart(self):
        entered, release = threading.Event(), threading.Event()
        handle = EventGatedTextHandle(entered, release)
        logger = self.make_logger(max_queue_bytes=4, open_file=lambda _path: handle)
        try:
            logger.start(Path("first.txt"))
            self.assertTrue(logger.write(make_message(b"1234")))
            self.assertTrue(entered.wait(1))
            self.assertFalse(logger.write(make_message(b"X")))
            release.set()
            self.assertFalse(logger.stop(wait=True, timeout_ms=2000))

            logger.start(Path("second.txt"))
            self.assertTrue(logger.write(make_message(b"ok")))
            self.assertFalse(logger.shutdown(timeout_ms=2000))
        finally:
            release.set()
            self.cleanup_logger(logger)

    def test_queue_peak_metric_includes_inflight_record_bytes(self):
        entered, release = threading.Event(), threading.Event()
        handle = EventGatedTextHandle(entered, release)
        logger = self.make_logger(max_queue_bytes=8, open_file=lambda _path: handle)
        try:
            logger.start(Path("metrics.txt"))
            self.assertTrue(logger.write(make_message(b"1234")))
            self.assertTrue(entered.wait(1))
            self.assertGreaterEqual(logger.peak_queue_bytes, 4)
        finally:
            release.set()
            self.cleanup_logger(logger)

    def test_write_failure_is_reported_and_not_reported_as_success(self):
        logger = self.make_logger(open_file=lambda _path: FailingTextHandle())
        failed = threading.Event()
        errors = []
        try:
            logger.error_occurred.connect(lambda code: (errors.append(code), failed.set()))
            logger.start(Path("full.txt"))
            self.assertTrue(logger.write(make_message(b"payload")))
            self.assertTrue(self.wait_for_event(failed, 2))
            self.assertIn("write_failed", errors)
            self.assertIn("simulated disk full", logger.last_error_detail)
            self.assertFalse(logger.shutdown(timeout_ms=2000))
        finally:
            self.cleanup_logger(logger)

    def test_open_failure_is_reported_to_the_active_session(self):
        def fail_open(_path):
            raise OSError("permission denied")

        logger = self.make_logger(open_file=fail_open)
        failed = threading.Event()
        errors = []
        try:
            logger.error_occurred.connect(lambda code: (errors.append(code), failed.set()))
            logger.start(Path("no-access.txt"))
            self.assertTrue(self.wait_for_event(failed, 2))
            self.assertIn("open_failed", errors)
            self.assertIn("permission denied", logger.last_error_detail)
            self.assertFalse(logger.shutdown(timeout_ms=2000))
        finally:
            self.cleanup_logger(logger)

    def test_shutdown_timeout_is_visible_and_can_be_joined_after_release(self):
        entered, release = threading.Event(), threading.Event()
        handle = EventGatedTextHandle(entered, release)
        logger = self.make_logger(open_file=lambda _path: handle)
        errors = []
        try:
            logger.error_occurred.connect(errors.append)
            logger.start(Path("slow.txt"))
            self.assertTrue(logger.write(make_message(b"payload")))
            self.assertTrue(entered.wait(1))
            self.assertFalse(logger.shutdown(timeout_ms=10))
            self.assertIn("shutdown_timeout", errors)
            release.set()
            self.assertTrue(logger.shutdown(timeout_ms=2000))
        finally:
            release.set()
            self.cleanup_logger(logger)


if __name__ == "__main__":
    unittest.main()
