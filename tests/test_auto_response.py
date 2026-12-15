import unittest

from embedded_serial_studio.response import AutoResponseEngine, AutoResponseRule, MatchType


def rule(match_type: str, pattern: str, response: str = "OK\\r\\n", **kwargs) -> AutoResponseRule:
    return AutoResponseRule(name=match_type, match_type=match_type,
                            match_pattern=pattern, response=response, **kwargs)


class AutoResponseMatchingTests(unittest.TestCase):
    def test_all_text_match_modes(self):
        cases = [
            (MatchType.EXACT.value, "AT", "AT\r\n"),
            (MatchType.CONTAINS.value, "ERROR", "x ERROR y"),
            (MatchType.PREFIX.value, "TEMP=", "TEMP=24\r\n"),
            (MatchType.SUFFIX.value, "READY", "MCU READY\n"),
            (MatchType.REGEX.value, r"ADC=(\d+)", "ADC=1234\r\n"),
        ]
        for match_type, pattern, text in cases:
            with self.subTest(match_type=match_type):
                engine = AutoResponseEngine([rule(match_type, pattern)])
                decisions = engine.evaluate(text.encode(), text, now=1.0)
                self.assertEqual(decisions[0].payload, b"OK\r\n")

    def test_hex_wildcard_matches_inside_chunk(self):
        item = rule(MatchType.HEX.value, "AA 55 ?? FF", "55 AA", response_type="HEX")
        engine = AutoResponseEngine([item])
        result = engine.evaluate(b"\x00\xaa\x55\x12\xff\x00", "", now=1.0)
        self.assertEqual(result[0].payload, b"\x55\xaa")

    def test_invalid_regex_and_hex_are_reported(self):
        engine = AutoResponseEngine()
        with self.assertRaisesRegex(ValueError, "regular expression"):
            engine.validate_rule(rule(MatchType.REGEX.value, "("))
        with self.assertRaisesRegex(ValueError, "HEX pattern token"):
            engine.validate_rule(rule(MatchType.HEX.value, "AA ZZ"))


class AutoResponseSafetyTests(unittest.TestCase):
    def test_per_rule_cooldown(self):
        engine = AutoResponseEngine([rule(MatchType.CONTAINS.value, "GO", cooldown_ms=500)])
        self.assertEqual(len(engine.evaluate(b"GO", "GO", now=1.0)), 1)
        self.assertEqual(engine.evaluate(b"GO", "GO", now=1.1), [])
        self.assertEqual(len(engine.evaluate(b"GO", "GO", now=1.6)), 1)

    def test_global_rate_limit(self):
        engine = AutoResponseEngine([rule(MatchType.CONTAINS.value, "GO", cooldown_ms=0)], maximum_rate=2)
        self.assertEqual(len(engine.evaluate(b"GO", "GO", now=1.0)), 1)
        self.assertEqual(len(engine.evaluate(b"GO", "GO", now=1.1)), 1)
        self.assertEqual(engine.evaluate(b"GO", "GO", now=1.2), [])
        self.assertEqual(len(engine.evaluate(b"GO", "GO", now=2.1)), 1)

    def test_recorded_response_echo_is_suppressed(self):
        engine = AutoResponseEngine([rule(MatchType.EXACT.value, "PING", "PING", cooldown_ms=0)], loop_window_ms=1000)
        decision = engine.evaluate(b"PING", "PING", now=1.0)[0]
        engine.record_sent(decision.payload, now=1.0)
        self.assertEqual(engine.evaluate(b"PING", "PING", now=1.1), [])
        self.assertEqual(len(engine.evaluate(b"PING", "PING", now=2.1)), 1)

    def test_trigger_counter_and_reset(self):
        item = rule(MatchType.EXACT.value, "AT", cooldown_ms=0)
        engine = AutoResponseEngine([item])
        engine.evaluate(b"AT", "AT", now=1.0)
        self.assertEqual(item.trigger_count, 1)
        engine.reset_runtime()
        self.assertEqual(item.trigger_count, 0)


if __name__ == "__main__":
    unittest.main()

