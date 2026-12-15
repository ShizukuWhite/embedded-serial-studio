"""Deterministic, hardware-free replay benchmark for receive batching."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import random
import sys
import time
from typing import Iterable

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from embedded_serial_studio.models import MessageDirection, SerialMessage
from embedded_serial_studio.ui.receive_batcher import ReceiveBatcher


@dataclass(frozen=True, slots=True)
class ReplayResult:
    input_bytes: int
    input_blocks: int
    output_bytes: int
    output_blocks: int
    batch_count: int
    max_pending_bytes: int
    elapsed_seconds: float
    raw_data: bytes


def replay_chunks(chunks: Iterable[bytes], max_batch_bytes: int = 65_536) -> ReplayResult:
    """Replay immutable read blocks through the production FIFO batcher."""
    batcher = ReceiveBatcher(max_batch_bytes)
    timestamp = datetime(2026, 1, 1)
    input_bytes = input_blocks = output_bytes = output_blocks = batch_count = 0
    max_pending_bytes = 0
    captured = bytearray()
    started = time.perf_counter()

    def collect_batch() -> None:
        nonlocal output_bytes, output_blocks, batch_count
        records = batcher.drain()
        if not records:
            return
        batch_count += 1
        for record in records:
            output_bytes += len(record.raw_data)
            output_blocks += 1
            captured.extend(record.raw_data)

    for chunk in chunks:
        payload = bytes(chunk)
        if not payload:
            continue
        input_bytes += len(payload)
        input_blocks += 1
        message = SerialMessage(timestamp, MessageDirection.RX, payload, "REPLAY")
        threshold_reached = batcher.add(message)
        max_pending_bytes = max(max_pending_bytes, batcher.pending_bytes)
        if threshold_reached:
            collect_batch()
    collect_batch()

    return ReplayResult(
        input_bytes=input_bytes,
        input_blocks=input_blocks,
        output_bytes=output_bytes,
        output_blocks=output_blocks,
        batch_count=batch_count,
        max_pending_bytes=max_pending_bytes,
        elapsed_seconds=time.perf_counter() - started,
        raw_data=bytes(captured),
    )


def _fixed_seed_chunks(total_bytes: int, seed: int) -> list[bytes]:
    rng = random.Random(seed)
    chunks: list[bytes] = []
    remaining = total_bytes
    while remaining:
        size = min(remaining, rng.randint(64, 2048))
        chunks.append(bytes(rng.getrandbits(8) for _ in range(size)))
        remaining -= size
    return chunks


def run_benchmark(seconds: float, seed: int, max_batch_bytes: int = 65_536) -> dict[str, object]:
    if seconds <= 0:
        raise ValueError("seconds must be positive.")

    scenarios = []
    for baud in (115_200, 921_600):
        target_bytes = round((baud / 10) * seconds)  # 8N1: one start + 8 data + one stop bit.
        replay = replay_chunks(_fixed_seed_chunks(target_bytes, seed + baud), max_batch_bytes)
        scenarios.append({
            "baud_equivalent": baud,
            "serial_format": "8N1",
            "target_bytes": target_bytes,
            "input_bytes": replay.input_bytes,
            "input_blocks": replay.input_blocks,
            "output_bytes": replay.output_bytes,
            "output_blocks": replay.output_blocks,
            "elapsed_seconds": round(replay.elapsed_seconds, 6),
            "input_mib_per_second": round(
                replay.input_bytes / max(replay.elapsed_seconds, 1e-12) / (1024 * 1024), 3),
            "batch_count": replay.batch_count,
            "max_pending_bytes": replay.max_pending_bytes,
            "accounting_ok": (
                replay.input_bytes == replay.output_bytes
                and replay.input_blocks == replay.output_blocks
            ),
        })
    return {
        "benchmark": "receive-batcher synthetic replay; excludes GUI, disk, and hardware",
        "seconds_equivalent": seconds,
        "seed": seed,
        "max_batch_bytes": max_batch_bytes,
        "scenarios": scenarios,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=3.0,
                        help="baud-equivalent replay duration per scenario (default: 3)")
    parser.add_argument("--seed", type=int, default=20260924,
                        help="fixed seed for deterministic chunk contents and sizes")
    parser.add_argument("--max-batch-bytes", type=int, default=65_536)
    args = parser.parse_args()
    print(json.dumps(run_benchmark(args.seconds, args.seed, args.max_batch_bytes),
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
