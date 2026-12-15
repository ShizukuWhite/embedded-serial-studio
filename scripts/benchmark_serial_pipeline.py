"""Run deterministic receive/plot/log component replays at two UART rates."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.serial_pipeline_replay import run_replay


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=3.0,
                        help="8N1 baud-equivalent duration per run (default: 3)")
    parser.add_argument("--chunk-size", type=int, default=256)
    parser.add_argument("--viewport-width", type=int, default=800)
    parser.add_argument("--log-queue-bytes", type=int, default=16_777_216)
    args = parser.parse_args(argv)
    if args.seconds <= 0:
        parser.error("--seconds must be positive")
    if args.chunk_size <= 0:
        parser.error("--chunk-size must be positive")
    if args.viewport_width < 0:
        parser.error("--viewport-width must not be negative")
    if args.log_queue_bytes <= 0:
        parser.error("--log-queue-bytes must be positive")

    all_integrity_ok = True
    for baud in (115_200, 921_600):
        byte_count = round((baud / 10) * args.seconds)
        try:
            metrics = run_replay(
                byte_count,
                baud,
                chunk_size=args.chunk_size,
                viewport_width=args.viewport_width,
                log_queue_bytes=args.log_queue_bytes,
            )
        except (OSError, RuntimeError, TimeoutError) as exc:
            print(json.dumps({"target_baud": baud, "error": str(exc)}, sort_keys=True))
            return 2
        record = asdict(metrics)
        print(json.dumps(record, sort_keys=True))
        all_integrity_ok = all_integrity_ok and metrics.integrity_ok
    return 0 if all_integrity_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
