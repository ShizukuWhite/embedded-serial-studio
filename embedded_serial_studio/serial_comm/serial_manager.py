"""GUI-facing serial service and connection state."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal
from serial.tools import list_ports

from .serial_config import SerialConfig
from .serial_worker import SerialWorker

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class PortInfo:
    device: str
    description: str

    @property
    def label(self) -> str:
        return f"{self.device} - {self.description}" if self.description else self.device


class SerialManager(QObject):
    """Expose signals and commands while keeping the handle in SerialWorker."""

    queue_full = Signal()
    raw_received = Signal(bytes)
    raw_transmitted = Signal(bytes)
    connected = Signal(str)
    disconnected = Signal(str)
    error_occurred = Signal(str)
    ports_changed = Signal(object)
    reconnect_scheduled = Signal(int)

    def __init__(self, serial_factory: Any | None = None) -> None:
        super().__init__()
        self._worker = SerialWorker() if serial_factory is None else SerialWorker(serial_factory)
        self._worker.data_received.connect(self.raw_received)
        self._worker.data_written.connect(self.raw_transmitted)
        self._worker.port_opened.connect(self._on_opened)
        self._worker.port_closed.connect(self._on_closed)
        self._worker.open_failed.connect(self._on_open_failed)
        self._worker.close_failed.connect(self._on_close_failed)
        self._worker.error_occurred.connect(self._on_worker_error)
        self._port = ""
        self._connected = False
        self._last_config: SerialConfig | None = None
        self._user_requested_close = False
        self._reconnect_enabled = False
        self._reconnect_attempt = 0
        self._opening = False
        self._retry_in_flight = False
        self._pending_open_config: SerialConfig | None = None
        self._device_close_requested = False
        self._known_ports: tuple[str, ...] = ()
        self._close_reason = "manual"
        self._monitor = QTimer(self); self._monitor.setInterval(1000); self._monitor.timeout.connect(self._poll_ports); self._monitor.start()
        self._reconnect_timer = QTimer(self); self._reconnect_timer.setSingleShot(True); self._reconnect_timer.timeout.connect(self._attempt_reconnect)
        self._worker.start()

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def port(self) -> str:
        return self._port

    @property
    def auto_reconnect(self) -> bool:
        return self._reconnect_enabled

    @property
    def reconnect_port(self) -> str:
        return self._last_config.port if self._last_config else ""

    @property
    def last_config(self) -> SerialConfig | None:
        return self._last_config

    def set_auto_reconnect(self, enabled: bool) -> None:
        self._reconnect_enabled = enabled
        if not enabled: self._reconnect_timer.stop(); self._reconnect_attempt = 0
        elif not self._connected: self._schedule_reconnect()

    @staticmethod
    def scan_ports() -> list[PortInfo]:
        result = [PortInfo(item.device, item.description or "") for item in list_ports.comports()]
        return sorted(result, key=lambda item: item.device)

    def set_external_port_monitoring(self, enabled: bool) -> None:
        """Let MainWindow share one OS port scan across many listeners."""
        if enabled:
            self._monitor.stop()
        elif not self._monitor.isActive():
            self._monitor.start()

    def update_available_ports(self, ports: list[PortInfo]) -> None:
        """Update connection/reconnect state from a shared port enumeration."""
        devices = tuple(item.device for item in ports)
        if devices != self._known_ports:
            self._known_ports = devices
            self.ports_changed.emit(ports)
        if (self._connected and self._port and self._port not in devices
                and not self._user_requested_close and not self._device_close_requested):
            self._device_close_requested = True
            self.error_occurred.emit("Serial device disconnected.")
            self._user_requested_close = False
            self._close_reason = "device_lost"
            self._worker.request_close()
        elif self._reconnect_enabled and not self._connected and self._last_config and self._last_config.port in devices:
            if not self._reconnect_timer.isActive():
                self._schedule_reconnect(immediate=True)

    def open(self, config: SerialConfig) -> None:
        config.validate()
        self._reconnect_timer.stop(); self._reconnect_attempt = 0
        self._last_config = config; self._user_requested_close = False; self._close_reason = "open"
        if self._opening:
            self._pending_open_config = config
        else:
            self._request_open(config, retry=False)

    def close(self) -> None:
        self._user_requested_close = True; self._close_reason = "manual"; self._reconnect_timer.stop(); self._reconnect_attempt = 0
        self._pending_open_config = None
        self._worker.request_close()

    @property
    def pending_bytes(self):
        return self._worker.pending_bytes

    def cancel_pending(self):
        self._worker.cancel_pending()

    def write(self, data: bytes) -> bool:
        if not data or self._user_requested_close or self._device_close_requested:
            return False
        if not self._worker.request_write(data):
            self.queue_full.emit()
            return False
        return True

    def shutdown(self, timeout_ms: int = 2000) -> bool:
        self._monitor.stop(); self._reconnect_timer.stop(); self._user_requested_close = True
        self._worker.request_stop()
        return self._worker.wait(timeout_ms)

    def _on_opened(self, port: str) -> None:
        was_retry = self._retry_in_flight
        self._opening = False; self._retry_in_flight = False
        if self._user_requested_close or (was_retry and not self._reconnect_enabled and self._pending_open_config is None):
            self._worker.request_close()
            return
        if self._pending_open_config is not None:
            config, self._pending_open_config = self._pending_open_config, None
            self._request_open(config, retry=False)
            return
        self._port, self._connected = port, True
        self._device_close_requested = False
        self._reconnect_attempt = 0; self._reconnect_timer.stop()
        self.connected.emit(port)

    def _on_closed(self, port: str) -> None:
        self._connected = False
        self._device_close_requested = False
        self.disconnected.emit(port)
        if not self._user_requested_close and self._close_reason != "reopen": self._schedule_reconnect()

    def _on_open_failed(self, message: str) -> None:
        was_retry = self._opening and self._retry_in_flight
        if self._opening:
            self._opening = False; self._retry_in_flight = False
            if self._pending_open_config is not None and not self._user_requested_close:
                config, self._pending_open_config = self._pending_open_config, None
                self._request_open(config, retry=False)
                return
        if not was_retry and not self._user_requested_close:
            LOGGER.warning("Serial port error: %s", message)
            self.error_occurred.emit(message)
        if not self._connected and not self._user_requested_close: self._schedule_reconnect()

    def _on_close_failed(self, message: str) -> None:
        self.error_occurred.emit(message)

    def _on_worker_error(self, message: str) -> None:
        if not self._user_requested_close:
            LOGGER.warning("Serial port error: %s", message)
            self.error_occurred.emit(message)

    def _poll_ports(self) -> None:
        self.update_available_ports(self.scan_ports())

    def _schedule_reconnect(self, immediate: bool = False) -> None:
        if (not self._reconnect_enabled or self._user_requested_close or not self._last_config
                or self._opening or self._reconnect_timer.isActive()): return
        delay = 0 if immediate else self.reconnect_delay(self._reconnect_attempt)
        self._reconnect_attempt += 1; self._reconnect_timer.start(delay); self.reconnect_scheduled.emit(delay)

    @staticmethod
    def reconnect_delay(attempt: int) -> int:
        return 1000

    def _request_open(self, config: SerialConfig, *, retry: bool) -> None:
        self._opening = True
        self._retry_in_flight = retry
        self._worker.request_open(config)

    def _attempt_reconnect(self) -> None:
        if self._reconnect_enabled and not self._connected and not self._user_requested_close and self._last_config and not self._opening:
            self._close_reason = "reconnect"
            self._request_open(self._last_config, retry=True)
