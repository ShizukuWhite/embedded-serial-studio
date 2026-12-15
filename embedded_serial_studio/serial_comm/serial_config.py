"""Validated serial port configuration."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class SerialConfig:
    port: str
    baudrate: int = 115200
    data_bits: int = 8
    stop_bits: float = 1.0
    parity: str = "None"
    flow_control: str = "None"
    read_timeout: float = 0.05
    write_timeout: float = 1.0

    def validate(self) -> None:
        if not self.port.strip():
            raise ValueError("Select a serial port.")
        if self.baudrate <= 0:
            raise ValueError("Baud rate must be greater than zero.")
        if self.data_bits not in (5, 6, 7, 8):
            raise ValueError("Data bits must be 5, 6, 7, or 8.")
        if self.stop_bits not in (1.0, 1.5, 2.0):
            raise ValueError("Stop bits must be 1, 1.5, or 2.")
        if self.parity not in ("None", "Odd", "Even", "Mark", "Space"):
            raise ValueError("Invalid parity setting.")
        if self.flow_control not in ("None", "RTS/CTS", "XON/XOFF"):
            raise ValueError("Invalid flow-control setting.")

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict[str, object]) -> "SerialConfig":
        allowed = cls.__dataclass_fields__.keys()
        return cls(**{key: value[key] for key in allowed if key in value})

