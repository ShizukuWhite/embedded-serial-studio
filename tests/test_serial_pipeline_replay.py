from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
import json
import tempfile
import unittest


class SerialPipelineReplayTests(unittest.TestCase):
    def _run_replay(self, *args, **kwargs):
        from scripts.serial_pipeline_replay import run_replay
        return run_replay(*args, **kwargs)

    def test_replay_preserves_binary_blocks_and_reports_bounded_render_data(self):
        with tempfile.TemporaryDirectory() as directory:
            metrics = self._run_replay(
                4097, 115200, chunk_size=97, viewport_width=320,
                log_path=Path(directory) / "replay.jsonl")
            self.assertEqual(metrics.input_bytes, 4097)
            self.assertEqual(metrics.received_bytes, 4097)
            self.assertEqual(metrics.logged_bytes, 4097)
            self.assertEqual(metrics.logged_blocks, metrics.input_blocks)
            self.assertTrue(metrics.integrity_ok)
            self.assertTrue(metrics.plot_impulse_preserved)
            self.assertEqual(metrics.rejected_messages, 0)
            self.assertLessEqual(metrics.max_receive_pending_bytes, 65_536 + 96)
            render_budget = max(10, 320 * 2)
            self.assertLessEqual(metrics.max_plot_points, max(4, render_budget * 4 // 5))
            self.assertGreater(metrics.refresh_count, 0)
            self.assertGreater(metrics.peak_memory_bytes, 0)

    def test_small_log_queue_reports_overload_without_claiming_integrity(self):
        with tempfile.TemporaryDirectory() as directory:
            metrics = self._run_replay(
                4097, 921600, chunk_size=97, log_queue_bytes=64,
                log_path=Path(directory) / "overloaded.jsonl")
            self.assertGreater(metrics.rejected_messages, 0)
            self.assertGreater(metrics.rejected_bytes, 0)
            self.assertFalse(metrics.integrity_ok)


class SerialPipelineCliTests(unittest.TestCase):
    def test_cli_reports_both_target_rates_and_required_metrics(self):
        from scripts.benchmark_serial_pipeline import main

        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["--seconds", "1"]), 0)
        records = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual([record["target_baud"] for record in records], [115200, 921600])
        required = {
            "elapsed_seconds", "refreshes_per_second", "max_plot_points",
            "logger_peak_queue_bytes", "logged_bytes", "rejected_messages",
            "integrity_ok", "peak_memory_bytes",
        }
        self.assertTrue(all(required <= record.keys() for record in records))
        self.assertTrue(all(record["integrity_ok"] for record in records))

    def test_cli_returns_nonzero_for_rejected_logging(self):
        from scripts.benchmark_serial_pipeline import main

        output = StringIO()
        with redirect_stdout(output):
            result = main(["--seconds", "0.001", "--chunk-size", "256",
                           "--log-queue-bytes", "64"])
        self.assertNotEqual(result, 0)
        records = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertFalse(all(record["integrity_ok"] for record in records))


if __name__ == "__main__":
    unittest.main()
