"""FIFO collection of serial messages for batched presentation work."""

from __future__ import annotations

from collections import deque

from embedded_serial_studio.models import SerialMessage


class ReceiveBatcher:
    def __init__(self, max_batch_bytes: int = 65_536) -> None:
        if max_batch_bytes <= 0:
            raise ValueError("Batch byte limit must be positive.")
        self.max_batch_bytes = max_batch_bytes
        self._messages: deque[SerialMessage] = deque()
        self._pending_bytes = 0

    @property
    def pending_bytes(self) -> int:
        return self._pending_bytes

    def add(self, message: SerialMessage) -> bool:
        self._messages.append(message)
        self._pending_bytes += len(message.raw_data)
        return self._pending_bytes >= self.max_batch_bytes

    def drain(self) -> list[SerialMessage]:
        messages = list(self._messages)
        self._messages.clear()
        self._pending_bytes = 0
        return messages
