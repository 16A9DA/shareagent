from __future__ import annotations

import fcntl
import os
import pty
import signal
import struct
import termios

READ_SIZE = 16384
EXEC_FAILED = 127


def _pack_size(cols: int, rows: int) -> bytes:
    return struct.pack("HHHH", rows, cols, 0, 0)


class PtyRunner:
    def __init__(self, argv: list[str]) -> None:
        self._argv = argv
        self.pid = -1
        self.fd = -1

    # The size is applied in the child before exec so the agent never sees a
    # stale 0x0 terminal on its first query.
    def start(self, cols: int, rows: int) -> None:
        pid, fd = pty.fork()
        if pid == 0:
            try:
                fcntl.ioctl(0, termios.TIOCSWINSZ, _pack_size(cols, rows))
                os.execvp(self._argv[0], self._argv)  # noqa: S606
            except OSError:
                os._exit(EXEC_FAILED)
        self.pid, self.fd = pid, fd

    # Returns b"" once the child has closed its side of the PTY. Linux reports
    # that as EIO, macOS as EOF.
    def read(self) -> bytes:
        try:
            return os.read(self.fd, READ_SIZE)
        except OSError:
            return b""

    def write(self, data: bytes) -> None:
        view = memoryview(data)
        while view:
            view = view[os.write(self.fd, view) :]

    # The kernel delivers SIGWINCH to the PTY's foreground process group when
    # the window size changes, so the agent redraws without extra signalling.
    def resize(self, cols: int, rows: int) -> None:
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, _pack_size(cols, rows))

    def terminate(self) -> None:
        try:
            os.kill(self.pid, signal.SIGHUP)
        except ProcessLookupError:
            return

    def wait(self) -> int:
        _, status = os.waitpid(self.pid, 0)
        os.close(self.fd)
        return os.waitstatus_to_exitcode(status)
