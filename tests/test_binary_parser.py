import struct
import unittest

from embedded_serial_studio.protocol import BinaryField, BinaryFrameParser, BinaryProtocolConfig
from embedded_serial_studio.protocol.checksums import crc16_ccitt, crc16_modbus


class BinaryParserTests(unittest.TestCase):
    def test_fixed_little_endian_fields_incremental(self):
        config = BinaryProtocolConfig(fields=[BinaryField("CH1", "int16"), BinaryField("CH2", "uint16")])
        parser = BinaryFrameParser(config); frame = b"\xaa\x55" + struct.pack("<hH", -123, 456)
        self.assertEqual(parser.feed(frame[:3]), [])
        result = parser.feed(frame[3:])
        self.assertEqual(result[0].values, {"CH1": -123.0, "CH2": 456.0})

    def test_all_numeric_types_big_endian_scale_offset(self):
        fields = [BinaryField(name, name, 2.0, 1.0) for name in ("uint8", "int8", "uint16", "int16", "uint32", "int32", "float32", "float64")]
        config = BinaryProtocolConfig(endian="Big", fields=fields)
        payload = struct.pack(">BbHhIifd", 2, -2, 3, -3, 4, -4, 1.5, -1.5)
        values = BinaryFrameParser(config).feed(b"\xaa\x55" + payload)[0].values
        self.assertEqual(values["uint8"], 5.0); self.assertEqual(values["int8"], -3.0)
        self.assertEqual(values["float64"], -2.0)

    def test_uint8_length_and_sum8(self):
        config = BinaryProtocolConfig(fields=[BinaryField("CH1", "uint16")], length_type="uint8", checksum="Sum8", checksum_scope="Header + Length + Payload")
        body = b"\xaa\x55\x02" + struct.pack("<H", 1000); frame = body + bytes([sum(body) & 0xFF])
        self.assertEqual(BinaryFrameParser(config).feed(frame)[0].values["CH1"], 1000.0)

    def test_crc_failure_resynchronizes_to_next_frame(self):
        config = BinaryProtocolConfig(fields=[BinaryField("CH1", "int16")], checksum="CRC16-MODBUS")
        payload1 = struct.pack("<h", 1); bad = b"\xaa\x55" + payload1 + b"\x00\x00"
        payload2 = struct.pack("<h", 2); good_body = b"\xaa\x55" + payload2; good = good_body + crc16_modbus(good_body).to_bytes(2, "little")
        parser = BinaryFrameParser(config); frames = parser.feed(b"noise" + bad + good)
        self.assertEqual([frame.values["CH1"] for frame in frames], [2.0]); self.assertEqual(parser.crc_errors, 1)

    def test_ccitt_and_uint16_big_endian_length_whole_frame(self):
        config = BinaryProtocolConfig(endian="Big", fields=[BinaryField("CH1", "float32")], length_type="uint16", length_includes="Whole Frame", checksum="CRC16-CCITT")
        payload = struct.pack(">f", 1.25); body = b"\xaa\x55" + struct.pack(">H", 2 + 2 + 4 + 2) + payload
        frame = body + crc16_ccitt(body).to_bytes(2, "big")
        self.assertAlmostEqual(BinaryFrameParser(config).feed(frame)[0].values["CH1"], 1.25)

    def test_invalid_config(self):
        with self.assertRaisesRegex(ValueError, "unique"):
            BinaryProtocolConfig(fields=[BinaryField("CH", "uint8"), BinaryField("CH", "uint8")]).validate()


if __name__ == "__main__": unittest.main()

