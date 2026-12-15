import unittest
import time
from unittest.mock import patch

import serial
from PySide6.QtCore import QObject
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from embedded_serial_studio.serial_comm.serial_config import SerialConfig
from embedded_serial_studio.serial_comm.serial_manager import PortInfo, SerialManager


class DummyWorker:
    def __init__(self): self.opens = []; self.closes = 0
    def request_open(self, config): self.opens.append(config)
    def request_close(self): self.closes += 1


class SerialReconnectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app = QApplication.instance() or QApplication([])

    def manager_stub(self):
        manager = SerialManager.__new__(SerialManager); QObject.__init__(manager)
        manager._worker = DummyWorker(); manager._last_config = SerialConfig("COM7")
        manager._connected = False; manager._port = "COM7"; manager._user_requested_close = False; manager._reconnect_enabled = True
        manager._reconnect_attempt = 0; manager._known_ports = (); manager._close_reason = "device_lost"
        manager._opening = False; manager._retry_in_flight = False; manager._pending_open_config = None
        manager._device_close_requested = False
        from PySide6.QtCore import QTimer
        manager._reconnect_timer = QTimer(); manager._reconnect_timer.setSingleShot(True); manager._reconnect_timer.timeout.connect(manager._attempt_reconnect)
        return manager

    def test_reconnect_uses_fixed_one_second_interval(self):
        self.assertEqual(SerialManager.reconnect_delay(0), 1000)
        self.assertEqual(SerialManager.reconnect_delay(3), 1000)
        self.assertEqual(SerialManager.reconnect_delay(10), 1000)

    def test_manual_close_prevents_reconnect(self):
        manager = self.manager_stub(); manager._user_requested_close = True; manager._schedule_reconnect()
        self.assertFalse(manager._reconnect_timer.isActive())

    def test_attempt_uses_last_config(self):
        manager = self.manager_stub(); manager._attempt_reconnect()
        self.assertEqual(manager._worker.opens, [manager._last_config])

    def test_manual_open_cancels_pending_reconnect_attempt(self):
        manager = self.manager_stub()
        manager._reconnect_timer.start(10000)
        manager._reconnect_attempt = 4
        manager.open(SerialConfig("COM8"))
        self.assertFalse(manager._reconnect_timer.isActive())
        self.assertEqual(manager._reconnect_attempt, 0)
        self.assertEqual(manager._worker.opens, [SerialConfig("COM8")])

    def test_failed_retry_is_quiet_and_schedules_next_fixed_retry(self):
        manager = self.manager_stub()
        errors, delays = [], []
        manager.error_occurred.connect(errors.append)
        manager.reconnect_scheduled.connect(delays.append)
        manager._attempt_reconnect()
        manager._on_open_failed("port is unavailable")
        self.assertEqual(errors, [])
        self.assertEqual(delays, [1000])
        self.assertTrue(manager._reconnect_timer.isActive())
        manager._reconnect_timer.stop()

    def test_port_scans_do_not_queue_overlapping_open_attempts(self):
        manager = self.manager_stub()
        manager._attempt_reconnect()
        manager.update_available_ports([PortInfo("COM7", "")])
        manager.update_available_ports([PortInfo("COM7", "")])
        self.assertEqual(manager._worker.opens, [SerialConfig("COM7")])
        self.assertFalse(manager._reconnect_timer.isActive())

    def test_unrelated_io_error_does_not_finish_an_open_attempt(self):
        manager = self.manager_stub()
        manager._attempt_reconnect()
        manager._on_worker_error("Serial port is not open.")
        self.assertTrue(manager._opening)
        self.assertTrue(manager._retry_in_flight)
        self.assertFalse(manager._reconnect_timer.isActive())
        manager.update_available_ports([PortInfo("COM7", "")])
        self.assertEqual(manager._worker.opens, [SerialConfig("COM7")])

    def test_unplug_scan_does_not_cancel_manual_close(self):
        manager = self.manager_stub()
        manager._connected = True
        manager.close()
        manager.update_available_ports([])
        self.assertTrue(manager._user_requested_close)
        self.assertEqual(manager._worker.closes, 1)
        manager._on_closed("COM7")
        self.assertFalse(manager._reconnect_timer.isActive())

    def test_repeated_unplug_scans_queue_only_one_close(self):
        manager = self.manager_stub()
        manager._connected = True
        manager.update_available_ports([])
        manager.update_available_ports([])
        self.assertEqual(manager._worker.closes, 1)

    def test_manual_open_during_retry_waits_and_uses_new_configuration(self):
        for retry_succeeds in (True, False):
            with self.subTest(retry_succeeds=retry_succeeds):
                manager = self.manager_stub()
                connected = []
                manager.connected.connect(connected.append)
                manager._attempt_reconnect()
                manager.open(SerialConfig("COM8"))
                self.assertEqual(manager._worker.opens, [SerialConfig("COM7")])
                if retry_succeeds:
                    manager._on_opened("COM7")
                else:
                    manager._on_open_failed("retry failed")
                self.assertEqual(manager._worker.opens, [SerialConfig("COM7"), SerialConfig("COM8")])
                self.assertEqual(connected, [])
                manager._on_opened("COM8")
                self.assertEqual(connected, ["COM8"])

    def test_disabling_reconnect_cancels_in_flight_success(self):
        manager = self.manager_stub()
        connected = []
        manager.connected.connect(connected.append)
        manager._attempt_reconnect()
        manager.set_auto_reconnect(False)
        manager._on_opened("COM7")
        self.assertEqual(connected, [])
        self.assertEqual(manager._worker.closes, 1)
        self.assertFalse(manager.is_connected)

    def test_manual_close_cancels_in_flight_retry(self):
        manager = self.manager_stub()
        manager._attempt_reconnect()
        manager.close()
        manager._on_opened("COM7")
        self.assertFalse(manager.is_connected)
        self.assertFalse(manager._reconnect_timer.isActive())

    def test_two_real_workers_retry_independently(self):
        class FakeHandle:
            def __init__(self, port):
                self.port = port
                self.is_open = True
                self.in_waiting = 0

            def read(self, _size):
                time.sleep(0.005)
                return b""

            def close(self):
                self.is_open = False

        attempts = []

        def intermittent_factory(**kwargs):
            attempts.append(kwargs["port"])
            if len(attempts) < 3:
                raise serial.SerialException("not available yet")
            return FakeHandle(kwargs["port"])

        first = SerialManager(intermittent_factory)
        second = SerialManager(lambda **kwargs: FakeHandle(kwargs["port"]))
        errors = []
        first.error_occurred.connect(errors.append)
        try:
            first.set_external_port_monitoring(True)
            second.set_external_port_monitoring(True)
            first.set_auto_reconnect(True)
            first.open(SerialConfig("COM7"))
            second.open(SerialConfig("COM8"))
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and not (first.is_connected and second.is_connected):
                QTest.qWait(25)
            self.assertTrue(first.is_connected)
            self.assertTrue(second.is_connected)
            self.assertEqual(attempts, ["COM7", "COM7", "COM7"])
            self.assertEqual(len(errors), 1)
        finally:
            self.assertTrue(first.shutdown(timeout_ms=2000))
            self.assertTrue(second.shutdown(timeout_ms=2000))

    def test_unplug_releases_old_handle_before_reopening_same_port(self):
        events = []
        handles = []

        class FakeHandle:
            def __init__(self, port):
                self.port = port
                self.is_open = True
                self.unplugged = False
                self.close_failures = 0

            @property
            def in_waiting(self):
                if self.unplugged:
                    raise serial.SerialException("device removed")
                return 0

            def read(self, _size):
                time.sleep(0.005)
                return b""

            def close(self):
                if self.unplugged and self.close_failures < 2:
                    self.close_failures += 1
                    events.append("close failed")
                    raise OSError("temporary close failure")
                self.is_open = False
                events.append("closed")

        def exclusive_factory(**kwargs):
            if handles and handles[-1].is_open:
                events.append("occupied")
                raise serial.SerialException("port already occupied")
            handle = FakeHandle(kwargs["port"])
            handles.append(handle)
            events.append("opened")
            return handle

        manager = SerialManager(exclusive_factory)
        connections = []
        manager.connected.connect(connections.append)
        try:
            manager.set_external_port_monitoring(True)
            manager.set_auto_reconnect(True)
            manager.open(SerialConfig("COM7"))
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline and not manager.is_connected:
                QTest.qWait(20)
            self.assertTrue(manager.is_connected)
            handles[0].unplugged = True
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and len(connections) < 2:
                QTest.qWait(20)
            self.assertEqual(connections, ["COM7", "COM7"])
            self.assertEqual(events[:4], ["opened", "close failed", "close failed", "closed"])
            self.assertEqual(events[4], "opened")
            self.assertNotIn("occupied", events)
        finally:
            self.assertTrue(manager.shutdown(timeout_ms=2000))

    def test_manual_close_retries_handle_release_without_reconnecting(self):
        class FakeHandle:
            def __init__(self, port):
                self.port = port
                self.is_open = True
                self.in_waiting = 0
                self.close_calls = 0

            def read(self, _size):
                time.sleep(0.005)
                return b""

            def close(self):
                self.close_calls += 1
                if self.close_calls == 1:
                    raise OSError("temporary close failure")
                self.is_open = False

        handles, errors, disconnected = [], [], []
        def factory(**kwargs):
            handle = FakeHandle(kwargs["port"])
            handles.append(handle)
            return handle

        manager = SerialManager(factory)
        manager.error_occurred.connect(errors.append)
        manager.disconnected.connect(disconnected.append)
        try:
            manager.set_external_port_monitoring(True)
            manager.set_auto_reconnect(True)
            manager.open(SerialConfig("COM7"))
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline and not manager.is_connected:
                QTest.qWait(20)
            self.assertTrue(manager.is_connected)
            manager.close()
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline and not disconnected:
                QTest.qWait(20)
            self.assertEqual(disconnected, ["COM7"])
            self.assertFalse(handles[0].is_open)
            self.assertEqual(handles[0].close_calls, 2)
            self.assertTrue(any("Could not close" in error for error in errors))
            QTest.qWait(1100)
            self.assertEqual(len(handles), 1)
            self.assertFalse(manager.is_connected)
        finally:
            self.assertTrue(manager.shutdown(timeout_ms=2000))


if __name__ == "__main__": unittest.main()
