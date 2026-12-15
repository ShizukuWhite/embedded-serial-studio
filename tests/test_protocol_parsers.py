import unittest

from embedded_serial_studio.protocol import AsciiLineParser, CsvParser, KeyValueParser


class ProtocolParserTests(unittest.TestCase):
    def test_ascii_incremental_chunks(self):
        parser = AsciiLineParser()
        self.assertEqual(parser.feed(b"12"), [])
        frames = parser.feed(b"3\r\n124\n")
        self.assertEqual([frame.values for frame in frames], [{"CH1": 123.0}, {"CH1": 124.0}])

    def test_csv_channels(self):
        frames = CsvParser().feed(b"123,456\n124.5,458.25\n")
        self.assertEqual(frames[0].values, {"CH1": 123.0, "CH2": 456.0})
        self.assertEqual(frames[1].values["CH2"], 458.25)

    def test_key_value_channels(self):
        frame = KeyValueParser().feed(b"CH1=123, CH2=456,Temp=24.5\n")[0]
        self.assertEqual(frame.values, {"CH1": 123.0, "CH2": 456.0, "Temp": 24.5})

    def test_malformed_line_does_not_poison_following_data(self):
        parser = CsvParser()
        frames = parser.feed(b"not,a,number\n1,2\n")
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].values, {"CH1": 1.0, "CH2": 2.0})

    def test_non_finite_is_rejected(self):
        self.assertEqual(AsciiLineParser().feed(b"nan\n1\n")[0].values, {"CH1": 1.0})


if __name__ == "__main__":
    unittest.main()

