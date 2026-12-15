"""UI-independent auto-response matching and safety enforcement."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import re
import time
from typing import Callable

from embedded_serial_studio.encoding import EncodingError, EncodingManager
from .response_rule import AutoResponseRule, MatchType, ResponseType


@dataclass(frozen=True, slots=True)
class ResponseDecision:
    rule_index: int
    rule_name: str
    payload: bytes
    delay_ms: int


class AutoResponseEngine:
    """Evaluate RX bytes and return safe, rate-limited response decisions."""

    def __init__(self, rules: list[AutoResponseRule] | None = None,
                 maximum_rate: int = 20, loop_window_ms: int = 1500,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.rules = list(rules or [])
        self.maximum_rate = max(1, maximum_rate)
        self.loop_window_ms = max(0, loop_window_ms)
        self.enabled = True
        self._clock = clock
        self._last_trigger: dict[tuple[int,int], float] = {}
        self._responses: deque[float] = deque()
        self._recent_payloads = {}

    def set_rules(self, rules: list[AutoResponseRule]) -> None:
        self.rules = list(rules)
        self._last_trigger.clear()

    def reset_runtime(self) -> None:
        self._last_trigger.clear()
        self._responses.clear()
        self._recent_payloads.clear()
        for rule in self.rules:
            rule.trigger_count = 0

    def forget(self, slot):
        self._recent_payloads.pop(slot, None)
        self._last_trigger = {k:v for k,v in self._last_trigger.items() if k[0] != slot}

    def evaluate(self, raw_data: bytes, decoded_text: str,
                 now: float | None = None, *, slot=0) -> list[ResponseDecision]:
        if not self.enabled or not raw_data:
            return []
        moment = self._clock() if now is None else now
        self._expire(moment, slot)
        if self._is_echo(raw_data, slot):
            return []
        decisions: list[ResponseDecision] = []
        for index, rule in enumerate(self.rules):
            if not rule.enabled or not rule.match_pattern:
                continue
            if not self._matches(rule, raw_data, decoded_text):
                continue
            last = self._last_trigger.get((slot,index))
            if last is not None and (moment - last) * 1000 < max(0, rule.cooldown_ms):
                continue
            if len(self._responses) >= self.maximum_rate:
                break
            payload = self.build_response(rule)
            rule.trigger_count += 1
            self._last_trigger[slot,index] = moment
            self._responses.append(moment)
            decisions.append(ResponseDecision(index, rule.name, payload, max(0, rule.delay_ms)))
        return decisions

    def record_sent(self, payload: bytes, now: float | None = None, *, slot=0) -> None:
        """Register an actual automatic TX for subsequent device-echo suppression."""
        if payload:
            self._recent_payloads.setdefault(slot, deque(maxlen=100)).append((self._clock() if now is None else now, bytes(payload)))

    def validate_rule(self, rule: AutoResponseRule) -> None:
        if rule.match_type not in {item.value for item in MatchType}:
            raise ValueError(f"Unknown match type: {rule.match_type}")
        if not rule.match_pattern:
            raise ValueError("Match pattern cannot be empty.")
        if rule.match_type == MatchType.REGEX.value:
            try:
                re.compile(rule.match_pattern)
            except re.error as exc:
                raise ValueError(f"Invalid regular expression: {exc}") from exc
        if rule.match_type == MatchType.HEX.value:
            self._parse_hex_pattern(rule.match_pattern)
        self.build_response(rule)

    @staticmethod
    def _unescape_text(value: str) -> str:
        """Interpret only common communication escapes, not Python expressions."""
        result: list[str] = []
        index = 0
        escapes = {"r": "\r", "n": "\n", "t": "\t", "\\": "\\"}
        while index < len(value):
            if value[index] == "\\" and index + 1 < len(value) and value[index + 1] in escapes:
                result.append(escapes[value[index + 1]])
                index += 2
            else:
                result.append(value[index]); index += 1
        return "".join(result)

    def build_response(self, rule: AutoResponseRule) -> bytes:
        if rule.response_type == ResponseType.HEX.value:
            payload = EncodingManager.parse_hex(rule.response)
            if not payload:
                raise ValueError("Response cannot be empty.")
            return payload
        if rule.response_type != ResponseType.TEXT.value:
            raise ValueError(f"Unknown response type: {rule.response_type}")
        payload = EncodingManager.encode(self._unescape_text(rule.response), rule.encoding, "replace")
        if not payload:
            raise ValueError("Response cannot be empty.")
        return payload

    def _matches(self, rule: AutoResponseRule, raw_data: bytes, text: str) -> bool:
        kind = rule.match_type
        pattern = self._unescape_text(rule.match_pattern)
        normalized = text.rstrip("\r\n")
        if kind == MatchType.EXACT.value:
            return normalized == pattern
        if kind == MatchType.CONTAINS.value:
            return pattern in text
        if kind == MatchType.PREFIX.value:
            return normalized.startswith(pattern)
        if kind == MatchType.SUFFIX.value:
            return normalized.endswith(pattern)
        if kind == MatchType.REGEX.value:
            try:
                return re.search(rule.match_pattern, text) is not None
            except re.error as exc:
                raise ValueError(f"Invalid regular expression in '{rule.name}': {exc}") from exc
        if kind == MatchType.HEX.value:
            return self._hex_matches(raw_data, self._parse_hex_pattern(rule.match_pattern))
        raise ValueError(f"Unknown match type: {kind}")

    @staticmethod
    def _parse_hex_pattern(pattern: str) -> tuple[int | None, ...]:
        tokens = pattern.split()
        if not tokens:
            raise ValueError("HEX pattern cannot be empty.")
        result: list[int | None] = []
        for token in tokens:
            if token == "??":
                result.append(None)
            elif re.fullmatch(r"[0-9A-Fa-f]{2}", token):
                result.append(int(token, 16))
            else:
                raise ValueError(f"Invalid HEX pattern token: {token}")
        return tuple(result)

    @staticmethod
    def _hex_matches(data: bytes, pattern: tuple[int | None, ...]) -> bool:
        if len(pattern) > len(data):
            return False
        for offset in range(len(data) - len(pattern) + 1):
            if all(expected is None or data[offset + index] == expected
                   for index, expected in enumerate(pattern)):
                return True
        return False

    def _expire(self, now: float, slot) -> None:
        while self._responses and now - self._responses[0] >= 1.0:
            self._responses.popleft()
        window = self.loop_window_ms / 1000
        recent = self._recent_payloads.get(slot)
        while recent and now - recent[0][0] > window:
            recent.popleft()

    def _is_echo(self, raw_data: bytes, slot) -> bool:
        return any(payload == raw_data for _timestamp, payload in self._recent_payloads.get(slot, ()))
