"""Deterministic component replay through receive, plot storage and log paths."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import json
from pathlib import Path
import random
import tempfile
import time
import tracemalloc

from embedded_serial_studio.logging_service import LogFormat, LogManager
from embedded_serial_studio.models import MessageDirection, SerialMessage
from embedded_serial_studio.plot.ring_buffer import MultiChannelBuffer
from embedded_serial_studio.protocol import SampleFrame
from embedded_serial_studio.ui.receive_batcher import ReceiveBatcher


@dataclass(frozen=True, slots=True)
class ReplayMetrics:
    target_baud: int
    input_bytes: int
    input_blocks: int
    received_bytes: int
    logged_bytes: int
    logged_blocks: int
    plot_impulse_preserved: bool
    refresh_count: int
    elapsed_seconds: float
    refreshes_per_second: float
    max_receive_pending_bytes: int
    max_plot_points: int
    logger_peak_queue_bytes: int
    rejected_messages: int
    rejected_bytes: int
    integrity_ok: bool
    peak_memory_bytes: int


def _deterministic_payload(byte_count: int) -> bytes:
    if byte_count < 0:
        raise ValueError("byte_count must not be negative.")
    prefix = bytes((0x00, 0xFF))[:byte_count]
    remaining = byte_count - len(prefix)
    rng = random.Random(0x455353)
    return prefix + bytes(rng.getrandbits(8) for _ in range(remaining))


def run_replay(
    byte_count: int,
    target_baud: int,
    *,
    chunk_size: int = 256,
    viewport_width: int = 800,
    log_queue_bytes: int = 16_777_216,
    log_path: Path | None = None,
) -> ReplayMetrics:
    """Replay binary read blocks through the production batching, plot and logger.

    This is a deterministic component benchmark: it deliberately does not open
    a serial port, construct a QWidget, or measure Qt painting. ``max_plot_points``
    is the pre-render sample count for this analog-style replay; it does not
    model digital staircase expansion.
    """
    if byte_count < 0:
        raise ValueError("byte_count must not be negative.")
    if target_baud <= 0:
        raise ValueError("target_baud must be positive.")
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive.")
    if viewport_width < 0:
        raise ValueError("viewport_width must not be negative.")
    if log_queue_bytes <= 0:
        raise ValueError("log_queue_bytes must be positive.")

    tracemalloc.start()
    owned_temp = None
    logger = None
    shutdown_requested = False
    try:
        owned_temp = tempfile.TemporaryDirectory() if log_path is None else None
        destination = Path(log_path) if log_path is not None else Path(owned_temp.name) / "replay.jsonl"
        if destination.exists() and destination.stat().st_size:
            raise FileExistsError(f"Replay log must be empty before use: {destination}")
        destination.parent.mkdir(parents=True, exist_ok=True)

        payload = _deterministic_payload(byte_count)
        chunks = [payload[start:start + chunk_size] for start in range(0, byte_count, chunk_size)]
        batcher = ReceiveBatcher()
        sample_capacity = max(1, min(byte_count, 100_000))
        plot_buffer = MultiChannelBuffer(sample_capacity)
        render_point_budget = max(10, viewport_width * 2)
        max_points = max(4, render_point_budget * 4 // 5)
        logger = LogManager(max_queue_bytes=log_queue_bytes)
        error_codes: list[str] = []
        logger.error_occurred.connect(error_codes.append)
        logger.start(destination, LogFormat.RAW_JSONL)

        input_bytes = sum(map(len, chunks))
        input_blocks = len(chunks)
        accepted_records: list[bytes] = []
        received_bytes = 0
        refresh_count = 0
        plot_impulse_preserved = False
        max_receive_pending_bytes = 0
        max_plot_points = 0
        started = time.perf_counter()

        def refresh_batch() -> None:
            nonlocal received_bytes, refresh_count, max_plot_points, plot_impulse_preserved
            messages = batcher.drain()
            if not messages:
                return
            refresh_count += 1
            for message in messages:
                received_bytes += len(message.raw_data)
                for value in message.raw_data:
                    plot_buffer.append(SampleFrame({"RX": float(value)}))
            end_index = plot_buffer.sample_index - 1
            start_index = max(0, end_index - sample_capacity + 1)
            plotted = plot_buffer.window_snapshot(start_index, end_index, max_points)
            max_plot_points = max(
                max_plot_points,
                max((len(indices) for indices, _values in plotted.values()), default=0),
            )
            if "RX" in plotted:
                indices, values = plotted["RX"]
                plot_impulse_preserved = plot_impulse_preserved or any(
                    int(index) == 1 and float(value) == 255.0
                    for index, value in zip(indices, values)
                )

        base_time = datetime(2026, 1, 1)
        for block_index, chunk in enumerate(chunks):
            message = SerialMessage(
                base_time + timedelta(microseconds=block_index),
                MessageDirection.RX,
                chunk,
                "REPLAY",
                None,
            )
            if logger.write(message):
                accepted_records.append(chunk)
            threshold_reached = batcher.add(message)
            max_receive_pending_bytes = max(max_receive_pending_bytes, batcher.pending_bytes)
            if threshold_reached:
                refresh_batch()
        refresh_batch()

        stop_ok = logger.stop(wait=True, timeout_ms=10_000)
        shutdown_ok = logger.shutdown(timeout_ms=10_000)
        shutdown_requested = True
        if "shutdown_timeout" in error_codes:
            raise TimeoutError(logger.last_error_detail or "Log writer shutdown timed out.")
        if not stop_ok and not any(
            code in error_codes for code in ("queue_full", "open_failed", "write_failed")
        ):
            raise TimeoutError(logger.last_error_detail or "Log close did not finish.")
        if not shutdown_ok and "shutdown_timeout" in error_codes:
            raise TimeoutError(logger.last_error_detail or "Log writer shutdown timed out.")

        actual_records = []
        log_parse_ok = True
        try:
            if destination.exists():
                for line in destination.read_text(encoding="utf-8").splitlines():
                    actual_records.append(json.loads(line))
        except (OSError, ValueError, KeyError, TypeError):
            actual_records = []
            log_parse_ok = False

        try:
            actual_raw = [bytes.fromhex(record["raw_hex"]) for record in actual_records]
        except (KeyError, TypeError, ValueError):
            actual_raw = []
            log_parse_ok = False
        actual_bytes = sum(map(len, actual_raw))
        rejected_messages, rejected_bytes = logger.rejected_counts
        expected_raw = accepted_records
        logged_order_ok = actual_raw == expected_raw
        integrity_ok = (
            rejected_messages == 0
            and rejected_bytes == 0
            and log_parse_ok
            and logged_order_ok
            and b"".join(actual_raw) == payload
            and received_bytes == input_bytes
        )
        elapsed_seconds = time.perf_counter() - started
        _current, peak_memory_bytes = tracemalloc.get_traced_memory()

        return ReplayMetrics(
            target_baud=target_baud,
            input_bytes=input_bytes,
            input_blocks=input_blocks,
            received_bytes=received_bytes,
            logged_bytes=actual_bytes,
            logged_blocks=len(actual_records),
            plot_impulse_preserved=plot_impulse_preserved,
            refresh_count=refresh_count,
            elapsed_seconds=elapsed_seconds,
            refreshes_per_second=refresh_count / max(elapsed_seconds, 1e-12),
            max_receive_pending_bytes=max_receive_pending_bytes,
            max_plot_points=max_plot_points,
            logger_peak_queue_bytes=logger.peak_queue_bytes,
            rejected_messages=rejected_messages,
            rejected_bytes=rejected_bytes,
            integrity_ok=integrity_ok,
            peak_memory_bytes=peak_memory_bytes,
        )
    finally:
        if logger is not None and not shutdown_requested:
            logger.shutdown(timeout_ms=2_000)
        if owned_temp is not None:
            owned_temp.cleanup()
        tracemalloc.stop()
