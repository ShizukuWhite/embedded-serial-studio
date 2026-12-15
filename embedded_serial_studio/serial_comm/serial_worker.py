"""Non-blocking serial I/O worker with a thread-safe command queue."""

from __future__ import annotations

import logging
import threading
from collections import deque
import time
from typing import Any

import serial
from PySide6.QtCore import QThread, Signal

from .serial_config import SerialConfig

LOGGER = logging.getLogger(__name__)


class SerialWorker(QThread):
    """Own the serial handle entirely inside a dedicated QThread."""

    data_received = Signal(bytes)
    data_written = Signal(bytes)
    port_opened = Signal(str)
    port_closed = Signal(str)
    open_failed = Signal(str)
    close_failed = Signal(str)
    error_occurred = Signal(str)

    def __init__(self, serial_factory: Any = serial.Serial) -> None:
        super().__init__()
        self._factory = serial_factory
        self._commands = deque()
        self._lock = threading.Lock()
        self._queued_bytes = 0
        self._queued_writes = 0
        self._serial: serial.SerialBase | None = None
        self._running = True
        self._close_pending = False
        self._next_close_retry = 0.0

    def request_open(self, config: SerialConfig) -> None:
        self._control("open", config)

    def request_close(self) -> None:
        self._control("close")

    @property
    def pending_bytes(self):
        with self._lock:
            return self._queued_bytes

    def _discard_locked(self):
        self._commands = deque(c for c in self._commands if c[0] != "write")
        self._queued_bytes = self._queued_writes = 0

    def cancel_pending(self):
        with self._lock:
            self._discard_locked()

    def _control(self, kind, value=None):
        with self._lock:
            self._discard_locked()
            self._commands.append((kind,value))

    def request_write(self, data: bytes) -> bool:
        with self._lock:
            if self._queued_bytes + len(data) > 1048576 or self._queued_writes >= 512:
                return False
            self._queued_bytes += len(data)
            self._queued_writes += 1
            self._commands.append(("write", bytes(data)))
            return True

    def request_stop(self) -> None:
        self._control("stop")

    def run(self) -> None:
        while self._running:
            self._drain_commands()
            if not self._running:
                break
            if self._close_pending:
                if time.monotonic() >= self._next_close_retry:
                    self._close_serial()
                self.msleep(20)
            elif self._serial and self._serial.is_open:
                self._read_available()
            else:
                self.msleep(20)

    def _drain_commands(self) -> None:
        for _ in range(16):
            with self._lock:
                if not self._commands:
                    return
                command, payload = self._commands.popleft()
                if command == "write":
                    self._queued_writes -= 1
                    self._queued_bytes -= len(payload)
            if command == "open" and isinstance(payload, SerialConfig):
                self._open_serial(payload)
            elif command == "close":
                self._close_serial()
            elif command == "write" and isinstance(payload, bytes):
                self._write(payload)
            elif command == "stop":
                self._close_serial()
                self._running = False
                return

    def _open_serial(self, config: SerialConfig) -> None:
        if not self._close_serial(emit_signal=False):
            self.open_failed.emit("The previous serial port could not be closed.")
            return
        try:
            config.validate()
            parity = {
                "None": serial.PARITY_NONE, "Odd": serial.PARITY_ODD,
                "Even": serial.PARITY_EVEN, "Mark": serial.PARITY_MARK,
                "Space": serial.PARITY_SPACE,
            }[config.parity]
            stopbits = {1.0: serial.STOPBITS_ONE, 1.5: serial.STOPBITS_ONE_POINT_FIVE,
                        2.0: serial.STOPBITS_TWO}[config.stop_bits]
            bytesize = {5: serial.FIVEBITS, 6: serial.SIXBITS, 7: serial.SEVENBITS,
                        8: serial.EIGHTBITS}[config.data_bits]
            self._serial = self._factory(
                port=config.port, baudrate=config.baudrate, bytesize=bytesize,
                stopbits=stopbits, parity=parity,
                rtscts=config.flow_control == "RTS/CTS",
                xonxoff=config.flow_control == "XON/XOFF",
                timeout=config.read_timeout, write_timeout=config.write_timeout,
            )
            self.port_opened.emit(config.port)
        except (ValueError, KeyError, serial.SerialException, OSError) as exc:
            self._serial = None
            # Opening a missing port is expected during automatic reconnect.
            # The manager reports the initial failure, without logging a full
            # traceback for every periodic retry.
            LOGGER.debug("Failed to open serial port: %s", exc)
            self.open_failed.emit(str(exc))

    def _read_available(self) -> None:
        assert self._serial is not None
        try:
            waiting = self._serial.in_waiting
            data = self._serial.read(max(1, min(waiting, 65536)))
            if data:
                self.data_received.emit(bytes(data))
        except (serial.SerialException, OSError) as exc:
            LOGGER.warning("Serial device disconnected: %s", exc)
            self.error_occurred.emit(f"Serial device disconnected: {exc}")
            self.cancel_pending()
            self._close_serial()

    def _write(self, data: bytes) -> None:
        if self._close_pending:
            return
        if not self._serial or not self._serial.is_open:
            self.error_occurred.emit("Serial port is not open.")
            return
        try:
            written = self._serial.write(data)
            payload = data[:written]
            self.data_written.emit(payload)
            if written != len(data):
                self.error_occurred.emit(f"Partial write: {written}/{len(data)} bytes")
        except (serial.SerialException, serial.SerialTimeoutException, OSError) as exc:
            LOGGER.warning("Serial write failed: %s", exc)
            self.error_occurred.emit(f"Serial write failed: {exc}")

    def _close_serial(self, emit_signal: bool = True) -> bool:
        handle = self._serial
        if handle is None:
            self._close_pending = False
            return True
        port = str(getattr(handle, "port", ""))
        try:
            if handle.is_open:
                handle.close()
        except (serial.SerialException, OSError) as exc:
            if handle.is_open:
                if not self._close_pending:
                    LOGGER.warning("Serial close failed: %s", exc)
                    self.close_failed.emit(f"Could not close {port}: {exc}")
                self._close_pending = True
                self._next_close_retry = time.monotonic() + 0.25
                return False
        was_pending = self._close_pending
        self._serial = None
        self._close_pending = False
        if emit_signal or was_pending: self.port_closed.emit(port)
        return True
