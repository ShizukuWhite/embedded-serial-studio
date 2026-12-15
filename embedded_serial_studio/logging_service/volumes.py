"""Append to the requested file, then create non-overwriting numbered parts."""
import shutil
import time


class Volumes:
    def __init__(self, path, limit, notify):
        self.base = path
        self.limit = limit
        self.notify = notify
        self.part = 0
        self.path = path
        self.next_check = 0
        self.free = None
        path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = path.open('a', encoding='utf8', newline='')
        self.size = self.handle.tell()
        self._report()

    def _report(self):
        if time.monotonic() >= self.next_check:
            self.next_check = time.monotonic()+10
            try:
                self.free = shutil.disk_usage(self.base.parent).free
            except OSError:
                self.free = None
        self.notify(self.base, self.path, self.size, self.free)

    def _rotate(self):
        self.handle.close()
        while True:
            self.part += 1
            self.path = self.base.with_name(f"{self.base.stem}.part{self.part:04d}{self.base.suffix}")
            try:
                self.handle = self.path.open('x',encoding='utf8',newline='')
                self.size = 0
                return
            except FileExistsError:
                continue

    def write(self, text):
        total = len(text.encode('utf8'))
        if not self.limit or self.size+total <= self.limit:
            n = self.handle.write(text)
            self.size += total if n == len(text) else len(text[:n].encode('utf8'))
            return n
        for line in text.split('\n')[:-1] if text.endswith('\n') else [text]:
            record = line+'\n' if text.endswith('\n') else line
            size = len(record.encode('utf8'))
            if self.size and self.size+size > self.limit:
                self._rotate()
            if self.handle.write(record) != len(record):
                raise OSError("Incomplete log write")
            self.size += size
        return len(text)

    def flush(self):
        self.handle.flush()
        self._report()

    def close(self):
        self.handle.close()

