"""Incremental ANSI/VT100 control sequence tokenizer."""

from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True, slots=True)
class AnsiToken:
    kind: str
    value: str = ""
    params: tuple[int, ...] = ()


class AnsiParser:
    """Preserve incomplete CSI sequences between serial chunks."""

    CSI = re.compile(r"^\x1b\[([?0-9;]*)([A-Za-z])")

    def __init__(self) -> None:
        self._pending = ""

    def reset(self) -> None:
        self._pending = ""

    def feed(self, text: str) -> list[AnsiToken]:
        source = self._pending + text
        self._pending = ""
        result: list[AnsiToken] = []
        plain: list[str] = []

        def flush() -> None:
            if plain:
                result.append(AnsiToken("text", "".join(plain)))
                plain.clear()

        index = 0
        while index < len(source):
            char = source[index]
            if char == "\x1b":
                match = self.CSI.match(source[index:])
                if match:
                    flush()
                    raw_params, command = match.groups()
                    clean = raw_params.lstrip("?")
                    params = tuple(int(item) if item else 0 for item in clean.split(";")) if clean else ()
                    result.append(AnsiToken("csi", command, params))
                    index += match.end()
                    continue
                tail = source[index:]
                if len(tail) == 1 or (tail.startswith("\x1b[") and not re.search(r"[A-Za-z]", tail[2:])):
                    flush(); self._pending = tail; break
                flush(); result.append(AnsiToken("escape", tail[:2])); index += min(2, len(tail)); continue
            if char == "\b":
                flush(); result.append(AnsiToken("backspace")); index += 1; continue
            if char == "\r":
                flush(); result.append(AnsiToken("carriage_return")); index += 1; continue
            plain.append(char); index += 1
        flush()
        return result

