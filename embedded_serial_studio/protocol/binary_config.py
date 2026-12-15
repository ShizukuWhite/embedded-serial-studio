"""Serializable custom binary frame definition."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import struct
from typing import Any

from embedded_serial_studio.encoding import EncodingManager


TYPE_FORMATS = {
    "uint8": "B", "int8": "b", "uint16": "H", "int16": "h",
    "uint32": "I", "int32": "i", "float32": "f", "float64": "d",
}


@dataclass(slots=True)
class BinaryField:
    name: str = "CH1"
    data_type: str = "int16"
    scale: float = 1.0
    offset: float = 0.0
    labels: str = ""

    def mapping(self):
        result = {}
        for pair in self.labels.split(","):
            if not pair.strip():
                continue
            key, sep, label = pair.partition("=")
            if not sep or not label.strip():
                raise ValueError("Expected 0=Off,1=On")
            result[int(key.strip(),0)] = label.strip()
        return result

    @property
    def size(self) -> int:
        try: return struct.calcsize(TYPE_FORMATS[self.data_type])
        except KeyError as exc: raise ValueError(f"Unsupported data type: {self.data_type}") from exc

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "BinaryField":
        allowed = cls.__dataclass_fields__.keys()
        return cls(**{key: value[key] for key in allowed if key in value})


@dataclass(slots=True)
class BinaryProtocolConfig:
    header: str = "AA 55"
    endian: str = "Little"
    fields: list[BinaryField] = field(default_factory=lambda: [BinaryField("CH1", "int16"), BinaryField("CH2", "int16")])
    length_type: str = "None"
    length_includes: str = "Payload"
    checksum: str = "None"
    checksum_scope: str = "Header + Length + Payload"
    max_payload_bytes: int = 4096

    @property
    def header_bytes(self) -> bytes:
        value = EncodingManager.parse_hex(self.header)
        if not value: raise ValueError("Frame header cannot be empty.")
        return value

    @property
    def endian_prefix(self) -> str:
        if self.endian == "Little": return "<"
        if self.endian == "Big": return ">"
        raise ValueError(f"Invalid byte order: {self.endian}")

    @property
    def payload_size(self) -> int:
        return sum(item.size for item in self.fields)

    @property
    def length_size(self) -> int:
        return {"None": 0, "uint8": 1, "uint16": 2}.get(self.length_type, -1)

    @property
    def checksum_size(self) -> int:
        return {"None": 0, "Sum8": 1, "XOR8": 1, "CRC16-MODBUS": 2, "CRC16-CCITT": 2}.get(self.checksum, -1)

    def validate(self) -> None:
        self.header_bytes
        if self.length_size < 0: raise ValueError(f"Invalid length type: {self.length_type}")
        if self.checksum_size < 0: raise ValueError(f"Invalid checksum: {self.checksum}")
        if self.length_includes not in ("Payload", "Payload + Checksum", "Whole Frame"):
            raise ValueError("Invalid length meaning.")
        if self.checksum_scope not in ("Payload", "Length + Payload", "Header + Length + Payload"):
            raise ValueError("Invalid checksum scope.")
        if not self.fields: raise ValueError("At least one field is required.")
        names = [field.name.strip() for field in self.fields]
        if any(not name for name in names) or len(names) != len(set(names)):
            raise ValueError("Field names must be non-empty and unique.")
        if self.length_size:
            n = self.payload_size
            if self.length_includes != "Payload":
                n += self.checksum_size
            if self.length_includes == "Whole Frame":
                n += len(self.header_bytes)+self.length_size
            if n >= 1 << (8*self.length_size):
                raise ValueError("Frame length exceeds length field capacity.")
        self.endian_prefix
        for item in self.fields:
            item.size
            item.mapping()
        if self.payload_size > self.max_payload_bytes: raise ValueError("Configured payload is too large.")

    def to_dict(self) -> dict[str, Any]: return asdict(self)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "BinaryProtocolConfig":
        if not isinstance(value, dict): raise ValueError("Binary protocol must be an object.")
        kwargs = {key: value[key] for key in cls.__dataclass_fields__ if key in value and key != "fields"}
        if isinstance(value.get("fields"), list): kwargs["fields"] = [BinaryField.from_dict(item) for item in value["fields"] if isinstance(item, dict)]
        return cls(**kwargs)

