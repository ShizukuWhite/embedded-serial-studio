"""One bounded stream per connection. Delimiters remain in returned frames."""
from dataclasses import dataclass, field


@dataclass
class Framer:
    mode: str
    size: int = 1
    head: bytes = b''
    tail: bytes = b''
    buf: bytearray = field(default_factory=bytearray)
    overflow: bool = False
    limit = 65536

    def feed(self, data):
        if self.mode == 'Raw':
            return [data]
        self.buf.extend(data)
        if self.mode == 'Idle':
            if len(self.buf) > self.limit:
                self.buf.clear()
                self.overflow = True
            return []
        if self.mode == 'Fixed':
            end = len(self.buf) // self.size * self.size
            result = [bytes(self.buf[i:i+self.size]) for i in range(0, end, self.size)]
            del self.buf[:end]
            return result
        delimiter = {'CR': b'\r', 'LF': b'\n', 'CRLF': b'\r\n'}.get(self.mode, self.tail)
        if not delimiter:
            raise ValueError('Missing delimiter')
        pos = 0
        frames = []
        while True:
            if self.head:
                cursor = pos
                pos = self.buf.find(self.head, pos)
                if pos < 0:
                    pos = max(0, len(self.buf) - len(self.head) + 1, cursor)
                    break
            end = self.buf.find(delimiter, pos + len(self.head))
            if end < 0:
                if len(self.buf) - pos > self.limit:
                    self.overflow = not self.head
                    pos = len(self.buf) - max(len(delimiter), len(self.head)) + 1
                break
            end += len(delimiter)
            if not self.overflow and end - pos <= self.limit:
                frames.append(bytes(self.buf[pos:end]))
            self.overflow = False
            pos = end
        del self.buf[:pos]
        return frames

    def idle_frame(self):
        data = b'' if self.overflow else bytes(self.buf)
        self.buf.clear()
        self.overflow = False
        return data
