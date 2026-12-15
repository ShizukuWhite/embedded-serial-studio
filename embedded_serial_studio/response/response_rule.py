"""Serializable auto-response rule definitions."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any


class MatchType(str, Enum):
    EXACT = "Exact"
    CONTAINS = "Contains"
    PREFIX = "Prefix"
    SUFFIX = "Suffix"
    REGEX = "Regex"
    HEX = "HEX Pattern"


class ResponseType(str, Enum):
    TEXT = "Text"
    HEX = "HEX"


@dataclass(slots=True)
class AutoResponseRule:
    enabled: bool = True
    name: str = "New Rule"
    match_type: str = MatchType.EXACT.value
    match_pattern: str = ""
    response: str = ""
    response_type: str = ResponseType.TEXT.value
    delay_ms: int = 0
    encoding: str = "UTF-8"
    cooldown_ms: int = 250
    trigger_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "AutoResponseRule":
        if not isinstance(value, dict):
            raise ValueError("Auto-response rule must be an object.")
        allowed = cls.__dataclass_fields__.keys()
        return cls(**{key: value[key] for key in allowed if key in value})

