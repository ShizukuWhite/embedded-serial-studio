"""Bounded shell-style send history."""

from __future__ import annotations


class SendHistory:
    def __init__(self, entries: list[str] | None = None, max_entries: int = 200) -> None:
        self.max_entries = max_entries
        self._entries = list(entries or [])[-max_entries:]
        self._cursor = len(self._entries)
        self._draft = ""

    @property
    def entries(self) -> list[str]:
        return list(self._entries)

    def add(self, value: str) -> None:
        if value and (not self._entries or self._entries[-1] != value):
            self._entries.append(value)
            del self._entries[:-self.max_entries]
        self._cursor = len(self._entries)
        self._draft = ""

    def previous(self, current: str = "") -> str:
        if not self._entries:
            return current
        if self._cursor == len(self._entries):
            self._draft = current
        self._cursor = max(0, self._cursor - 1)
        return self._entries[self._cursor]

    def next(self) -> str:
        if not self._entries:
            return self._draft
        self._cursor = min(len(self._entries), self._cursor + 1)
        return self._draft if self._cursor == len(self._entries) else self._entries[self._cursor]

