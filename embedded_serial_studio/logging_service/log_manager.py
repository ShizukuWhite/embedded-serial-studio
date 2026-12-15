"""Asynchronous FIFO communication logging with a single file owner."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from pathlib import Path
import threading
import time
from typing import Callable, TextIO

from PySide6.QtCore import QObject, Signal

from embedded_serial_studio.logging_service.log_format import (
    LogFormat,
    format_for_path,
    serialize_message,
)
from .volumes import Volumes
from embedded_serial_studio.models import SerialMessage


_FLUSH_BYTES = 65_536
_FLUSH_INTERVAL_SECONDS = 0.250


@dataclass(slots=True)
class _Command:
    kind: str
    session_id: int = 0
    path: Path | None = None
    log_format: LogFormat | None = None
    message: SerialMessage | None = None
    completed: threading.Event | None = None


def _open_log_file(path: Path) -> TextIO:
    path.parent.mkdir(parents=True, exist_ok=True)
    return path.open("a", encoding="utf-8", newline="")


class LogManager(QObject):
    """Accept log records without doing disk I/O on the caller's thread.

    The writer thread owns every file handle. ``queue_bytes`` covers records
    waiting in the command FIFO and records held in the writer's flush buffer.
    """

    error_occurred = Signal(str)

    def __init__(
        self,
        max_queue_bytes: int = 16_777_216,
        open_file: Callable[[Path], TextIO] | None = None,
    ) -> None:
        super().__init__()
        if max_queue_bytes <= 0:
            raise ValueError("Log queue capacity must be positive.")
        self._max_queue_bytes = max_queue_bytes
        self.volume_limit = 100*1048576
        self.volume_info = (None,0,None)
        self._open_file = open_file or self._open_volumes
        self._condition = threading.Condition(threading.RLock())
        self._commands: deque[_Command] = deque()
        self._thread = threading.Thread(
            target=self._writer_loop,
            name="EmbeddedSerialStudioLogWriter",
            daemon=True,
        )

        self._session_counter = 0
        self._latest_session_id: int | None = None
        self._write_session_id: int | None = None
        self._is_logging = False
        self._path: Path | None = None
        self._session_failed: set[int] = set()
        self._session_io_failed: set[int] = set()
        self._session_error_codes: dict[int, set[str]] = {}
        self._session_outstanding: dict[int, list[int]] = {}
        self._close_events: dict[int, threading.Event] = {}
        self._close_enqueued: set[int] = set()

        self._queue_bytes = 0
        self._peak_queue_bytes = 0
        self._rejected_messages = 0
        self._rejected_bytes = 0
        self._last_error_detail = ""
        self._any_session_failed = False
        self._shutdown_enqueued = False
        self._shutdown_event = threading.Event()
        self._worker_stopped = threading.Event()
        self._thread.start()

    def _open_volumes(self, path):
        def notify(base, current, size, free):
            with self._condition:
                if self._path == base:
                    self.volume_info = (current,size,free)
        return Volumes(path,self.volume_limit,notify)

    @property
    def path(self) -> Path | None:
        with self._condition:
            return self._path

    @property
    def queue_bytes(self) -> int:
        with self._condition:
            return self._queue_bytes

    @property
    def peak_queue_bytes(self) -> int:
        with self._condition:
            return self._peak_queue_bytes

    @property
    def rejected_counts(self) -> tuple[int, int]:
        with self._condition:
            return self._rejected_messages, self._rejected_bytes

    @property
    def last_error_detail(self) -> str:
        with self._condition:
            return self._last_error_detail

    def start(self, path: Path, log_format: LogFormat | None = None) -> None:
        path = Path(path)
        selected_format = log_format or format_for_path(path)
        with self._condition:
            if self._shutdown_enqueued:
                raise RuntimeError("The log manager has been shut down.")

            old_session = self._write_session_id
            if old_session is not None:
                self._is_logging = False
                self._path = None
                self._enqueue_close_locked(old_session)

            self._session_counter += 1
            session_id = self._session_counter
            self._latest_session_id = session_id
            self._write_session_id = session_id
            self._is_logging = True
            self._path = path
            self._session_failed.discard(session_id)
            self._session_io_failed.discard(session_id)
            self._session_error_codes[session_id] = set()
            self._session_outstanding[session_id] = [0, 0]
            self._rejected_messages = 0
            self._rejected_bytes = 0
            self._commands.append(_Command(
                "open", session_id, path=path, log_format=selected_format))
            self._condition.notify_all()

    def write(self, message: SerialMessage) -> bool:
        raw_size = len(message.raw_data)
        signal_error = False
        result = True
        with self._condition:
            session_id = self._write_session_id
            if session_id is None:
                return True

            if session_id in self._session_failed or not self._is_logging:
                if session_id in self._session_failed:
                    self._rejected_messages += 1
                    self._rejected_bytes += raw_size
                    result = False
                return result

            if self._queue_bytes + raw_size > self._max_queue_bytes:
                self._rejected_messages += 1
                self._rejected_bytes += raw_size
                self._session_failed.add(session_id)
                self._any_session_failed = True
                self._is_logging = False
                self._path = None
                self._last_error_detail = (
                    f"Log queue limit of {self._max_queue_bytes} bytes reached; "
                    f"rejected {self._rejected_messages} records / "
                    f"{self._rejected_bytes} bytes."
                )
                signal_error = self._mark_error_locked(session_id, "queue_full")
                self._enqueue_close_locked(session_id)
                self._condition.notify_all()
                result = False
            else:
                outstanding = self._session_outstanding.setdefault(session_id, [0, 0])
                outstanding[0] += 1
                outstanding[1] += raw_size
                self._queue_bytes += raw_size
                self._peak_queue_bytes = max(self._peak_queue_bytes, self._queue_bytes)
                self._commands.append(_Command("message", session_id, message=message))
                self._condition.notify_all()

        if signal_error:
            self.error_occurred.emit("queue_full")
        return result

    def stop(self, wait: bool = False, timeout_ms: int = 2000) -> bool:
        with self._condition:
            session_id = self._write_session_id
            if session_id is None:
                return True
            self._is_logging = False
            self._path = None
            completed = self._enqueue_close_locked(session_id)
            self._write_session_id = None
            self._condition.notify_all()

        if not wait:
            return True
        if not completed.wait(max(0, timeout_ms) / 1000):
            self._report_failure(session_id, "shutdown_timeout",
                                 f"Log close did not finish within {timeout_ms} ms.")
            return False
        with self._condition:
            return session_id not in self._session_failed

    def shutdown(self, timeout_ms: int = 2000) -> bool:
        with self._condition:
            session_id = self._write_session_id
            if not self._shutdown_enqueued:
                if session_id is not None:
                    self._is_logging = False
                    self._path = None
                    self._enqueue_close_locked(session_id)
                    self._write_session_id = None
                self._shutdown_enqueued = True
                self._commands.append(_Command("shutdown", completed=self._shutdown_event))
                self._condition.notify_all()
            if session_id is None:
                session_id = self._latest_session_id

        if not self._shutdown_event.wait(max(0, timeout_ms) / 1000):
            self._report_failure(
                session_id or 0,
                "shutdown_timeout",
                f"Log writer did not stop within {timeout_ms} ms; accepted records may remain unwritten.",
            )
            return False
        self._thread.join(timeout=max(0, timeout_ms) / 1000)
        if self._thread.is_alive():
            self._report_failure(
                session_id or 0,
                "shutdown_timeout",
                f"Log writer did not stop within {timeout_ms} ms; accepted records may remain unwritten.",
            )
            return False
        with self._condition:
            return not self._any_session_failed

    def _enqueue_close_locked(self, session_id: int) -> threading.Event:
        existing = self._close_events.get(session_id)
        if existing is not None:
            return existing
        completed = threading.Event()
        self._close_events[session_id] = completed
        self._close_enqueued.add(session_id)
        self._commands.append(_Command("close", session_id, completed=completed))
        self._condition.notify_all()
        return completed

    def _mark_error_locked(self, session_id: int, code: str) -> bool:
        codes = self._session_error_codes.setdefault(session_id, set())
        if code in codes:
            return False
        codes.add(code)
        return True

    def _report_failure(self, session_id: int, code: str, detail: str) -> None:
        with self._condition:
            self._last_error_detail = detail
            should_emit = self._mark_error_locked(session_id, code)
        if should_emit:
            self.error_occurred.emit(code)

    def _handle_io_failure(
        self,
        session_id: int,
        code: str,
        error: Exception,
        handles: dict[int, TextIO],
        formats: dict[int, LogFormat],
    ) -> None:
        handle = handles.pop(session_id, None)
        formats.pop(session_id, None)
        close_error = ""
        if handle is not None:
            try:
                handle.close()
            except Exception as exc:
                close_error = f"; additionally failed to close log: {exc}"

        with self._condition:
            if session_id in self._session_io_failed:
                return
            self._session_io_failed.add(session_id)
            self._session_failed.add(session_id)
            self._any_session_failed = True
            outstanding = self._session_outstanding.setdefault(session_id, [0, 0])
            lost_messages, lost_bytes = outstanding
            self._queue_bytes -= lost_bytes
            self._session_outstanding[session_id] = [0, 0]

            retained: deque[_Command] = deque()
            for command in self._commands:
                if command.kind == "message" and command.session_id == session_id:
                    continue
                retained.append(command)
            self._commands = retained

            if session_id == self._write_session_id:
                self._is_logging = False
                self._path = None
            self._last_error_detail = (
                f"{error}{close_error}; {lost_messages} accepted record(s) / "
                f"{lost_bytes} byte(s) could not be confirmed written."
            )
            should_emit = self._mark_error_locked(session_id, code)
            self._enqueue_close_locked(session_id)
            self._condition.notify_all()

        if should_emit:
            self.error_occurred.emit(code)

    @staticmethod
    def _write_all(handle: TextIO, text: str) -> None:
        offset = 0
        while offset < len(text):
            written = handle.write(text[offset:])
            if written is None or written <= 0:
                raise OSError("Log file write made no progress.")
            offset += written

    def _writer_loop(self) -> None:
        handles: dict[int, TextIO] = {}
        formats: dict[int, LogFormat] = {}
        buffer: list[tuple[int, str, int]] = []
        buffer_session: int | None = None
        buffer_deadline: float | None = None
        buffer_text_bytes = 0

        def flush_buffer() -> bool:
            nonlocal buffer, buffer_session, buffer_deadline, buffer_text_bytes
            if not buffer:
                return True
            session_id = buffer_session
            records = buffer
            buffer = []
            buffer_session = None
            buffer_deadline = None
            buffer_text_bytes = 0
            assert session_id is not None
            handle = handles.get(session_id)
            if handle is None:
                self._handle_io_failure(
                    session_id, "write_failed", OSError("Log file is not open."), handles, formats)
                return False
            try:
                self._write_all(handle, "".join(record for _sid, record, _size in records))
                handle.flush()
            except Exception as exc:
                self._handle_io_failure(session_id, "write_failed", exc, handles, formats)
                return False

            message_count = len(records)
            raw_bytes = sum(size for _sid, _record, size in records)
            with self._condition:
                outstanding = self._session_outstanding.setdefault(session_id, [0, 0])
                outstanding[0] -= message_count
                outstanding[1] -= raw_bytes
                self._queue_bytes -= raw_bytes
                self._condition.notify_all()
            return True

        try:
            while True:
                with self._condition:
                    while not self._commands:
                        if buffer_deadline is None:
                            self._condition.wait()
                        else:
                            remaining = buffer_deadline - time.monotonic()
                            if remaining <= 0:
                                break
                            self._condition.wait(remaining)
                    if self._commands:
                        command = self._commands.popleft()
                    else:
                        command = _Command("flush", buffer_session or 0)

                if command.kind == "open":
                    assert command.path is not None
                    assert command.log_format is not None
                    try:
                        handles[command.session_id] = self._open_file(command.path)
                        formats[command.session_id] = command.log_format
                    except Exception as exc:
                        self._handle_io_failure(
                            command.session_id, "open_failed", exc, handles, formats)

                elif command.kind == "message":
                    session_id = command.session_id
                    if session_id in self._session_io_failed:
                        continue
                    handle = handles.get(session_id)
                    message = command.message
                    if handle is None or message is None:
                        self._handle_io_failure(
                            session_id, "write_failed", OSError("Log message arrived before file open."),
                            handles, formats)
                        continue
                    if buffer and buffer_session != session_id:
                        flush_buffer()
                    if not buffer:
                        buffer_session = session_id
                        buffer_deadline = time.monotonic() + _FLUSH_INTERVAL_SECONDS
                    line = serialize_message(message, formats[session_id]) + "\n"
                    buffer.append((session_id, line, len(message.raw_data)))
                    buffer_text_bytes += len(line.encode("utf-8"))
                    if buffer_text_bytes >= _FLUSH_BYTES:
                        flush_buffer()

                elif command.kind == "flush":
                    flush_buffer()

                elif command.kind == "close":
                    session_id = command.session_id
                    succeeded = True
                    if buffer_session == session_id:
                        succeeded = flush_buffer()
                    handle = handles.pop(session_id, None)
                    formats.pop(session_id, None)
                    if handle is not None:
                        try:
                            handle.close()
                        except Exception as exc:
                            succeeded = False
                            self._handle_io_failure(
                                session_id, "write_failed", exc, handles, formats)
                    if command.completed is not None:
                        command.completed.set()

                elif command.kind == "shutdown":
                    if buffer:
                        flush_buffer()
                    for session_id, handle in list(handles.items()):
                        try:
                            handle.close()
                        except Exception as exc:
                            self._handle_io_failure(
                                session_id, "write_failed", exc, handles, formats)
                    handles.clear()
                    formats.clear()
                    if command.completed is not None:
                        command.completed.set()
                    return
        except Exception as exc:
            session_id = buffer_session or self._latest_session_id or 0
            self._handle_io_failure(
                session_id, "write_failed", exc, handles, formats)
        finally:
            self._worker_stopped.set()
            if self._shutdown_enqueued:
                self._shutdown_event.set()
