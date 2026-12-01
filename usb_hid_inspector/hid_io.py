"""Low-level access to /dev/hidrawN and /dev/input/eventN (stdlib only)."""
from __future__ import annotations

import errno
import fcntl
import os
from typing import List, Optional

_IOC_WRITE, _IOC_READ = 1, 2


def _ioc(direction: int, typ: str, nr: int, size: int) -> int:
    return (direction << 30) | (size << 16) | (ord(typ) << 8) | nr


def HIDIOCGFEATURE(length: int) -> int:
    return _ioc(_IOC_WRITE | _IOC_READ, "H", 0x07, length)


EVIOCGRAB = _ioc(_IOC_WRITE, "E", 0x90, 4)


class HidRaw:
    """Non-blocking reader for one hidraw node."""

    def __init__(self, path: str):
        self.path = path
        self.writable = True
        try:
            self.fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        except PermissionError:
            self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            self.writable = False

    def fileno(self) -> int:
        return self.fd

    def read_all(self, max_reports: int = 512) -> List[bytes]:
        out = []
        for _ in range(max_reports):
            try:
                data = os.read(self.fd, 4096)
            except BlockingIOError:
                break
            except OSError as exc:
                if exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                    break
                raise
            if not data:
                break
            out.append(data)
        return out

    def get_feature(self, report_id: int, length: int) -> Optional[bytes]:
        """GET_REPORT(Feature). length includes the report-ID byte."""
        length = max(2, min(length, 4096))
        buf = bytearray(length)
        buf[0] = report_id
        try:
            n = fcntl.ioctl(self.fd, HIDIOCGFEATURE(length), buf, True)
        except OSError:
            return None
        return bytes(buf[:n]) if n and n > 0 else None

    def close(self):
        try:
            os.close(self.fd)
        except OSError:
            pass


class EventGrab:
    """Exclusively grab an evdev node so its keystrokes/clicks don't reach the OS."""

    def __init__(self, path: str):
        self.path = path
        self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        try:
            fcntl.ioctl(self.fd, EVIOCGRAB, 1)
        except OSError:
            os.close(self.fd)
            raise

    def fileno(self) -> int:
        return self.fd

    def drain(self):
        try:
            while os.read(self.fd, 4096):
                pass
        except OSError:
            pass

    def release(self):
        try:
            fcntl.ioctl(self.fd, EVIOCGRAB, 0)
        except OSError:
            pass
        try:
            os.close(self.fd)
        except OSError:
            pass
