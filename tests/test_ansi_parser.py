import unittest

from embedded_serial_studio.terminal import AnsiParser


class AnsiParserTests(unittest.TestCase):
    def test_sgr_tokens(self):
        tokens = AnsiParser().feed("ready \x1b[31mERROR\x1b[0m")
        self.assertEqual([(token.kind, token.value, token.params) for token in tokens], [
            ("text", "ready ", ()), ("csi", "m", (31,)),
            ("text", "ERROR", ()), ("csi", "m", (0,)),
        ])

    def test_split_sequence_is_preserved(self):
        parser = AnsiParser()
        self.assertEqual(parser.feed("\x1b[3"), [])
        tokens = parser.feed("2mOK")
        self.assertEqual(tokens[0].params, (32,))
        self.assertEqual(tokens[1].value, "OK")

    def test_control_characters(self):
        tokens = AnsiParser().feed("ab\b\r")
        self.assertEqual([token.kind for token in tokens], ["text", "backspace", "carriage_return"])


if __name__ == "__main__":
    unittest.main()

