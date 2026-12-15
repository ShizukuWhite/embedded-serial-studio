"""Persistent models for reusable transmit commands."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(slots=True)
class MultiSendCommand:
    name: str = "Command"
    content: str = ""
    hex_mode: bool = False
    line_ending: str = "CRLF"
    shortcut: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "MultiSendCommand":
        if not isinstance(value, dict):
            raise ValueError("Multi-send command must be an object.")
        allowed = cls.__dataclass_fields__.keys()
        return cls(**{key: value[key] for key in allowed if key in value})

