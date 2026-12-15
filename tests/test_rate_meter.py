import unittest

from embedded_serial_studio.utils import RateMeter


class RateMeterTests(unittest.TestCase):
    def test_counter_delta_and_smoothing(self):
        meter = RateMeter(smoothing=1.0, clock=lambda: 0.0); meter.reset(now=0.0)
        self.assertEqual(meter.update(1024, 512, now=0.5), (2048.0, 1024.0))
        self.assertEqual(meter.update(2048, 512, now=1.0), (2048.0, 0.0))

    def test_counter_reset_does_not_produce_negative_rate(self):
        meter = RateMeter(smoothing=1.0, clock=lambda: 0.0); meter.reset(100, 100, now=0.0)
        self.assertEqual(meter.update(0, 0, now=1.0), (0.0, 0.0))


if __name__ == "__main__": unittest.main()
