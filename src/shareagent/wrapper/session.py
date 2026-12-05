from __future__ import annotations

import asyncio
import contextlib
import os
import shutil
import signal
import termios
import tty
from collections.abc import AsyncIterator, Iterator
from typing import Protocol

from shareagent.wrapper.pty_runner import PtyRunner


class Link(Protocol):
    async def send_output(self, data: bytes) -> None: ...

    async def send_resize(self, cols: int, rows: int) -> None: ...

    terminated: bool

    def incoming(self) -> AsyncIterator[str]: ...


@contextlib.contextmanager
def raw_mode(fd: int | None) -> Iterator[None]:
    if fd is None or not os.isatty(fd):
        yield
        return
    saved = termios.tcgetattr(fd)
    tty.setraw(fd)
    try:
        yield
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)


def _local_size(fd: int) -> tuple[int, int]:
    size = shutil.get_terminal_size(fallback=(80, 24))
    return (size.columns, size.lines) if os.isatty(fd) else (80, 24)


async def _forward_output(link: Link, queue: asyncio.Queue[bytes | None]) -> None:
    while (chunk := await queue.get()) is not None:
        await link.send_output(chunk)


async def _inject_input(link: Link, runner: PtyRunner) -> None:
    async for text in link.incoming():
        runner.write(text.encode())
    if link.terminated:
        runner.terminate()


# Runs the agent until its PTY closes and returns its exit code. Local keys go
# to the PTY, PTY bytes go to both the local screen and the relay, and text
# from the relay is written to the PTY as if typed.
async def run_session(runner: PtyRunner, link: Link, tty_in: int | None, tty_out: int) -> int:
    loop = asyncio.get_running_loop()
    out_q: asyncio.Queue[bytes | None] = asyncio.Queue()
    closed = asyncio.Event()
    runner.start(*_local_size(tty_out))

    def on_pty() -> None:
        data = runner.read()
        if not data:
            loop.remove_reader(runner.fd)
            closed.set()
            return
        os.write(tty_out, data)
        out_q.put_nowait(data)

    def on_key() -> None:
        if tty_in is None:
            return
        runner.write(os.read(tty_in, 4096))

    def on_winch() -> None:
        cols, rows = _local_size(tty_out)
        runner.resize(cols, rows)
        asyncio.ensure_future(link.send_resize(cols, rows))

    loop.add_reader(runner.fd, on_pty)
    if tty_in is not None:
        loop.add_reader(tty_in, on_key)
    loop.add_signal_handler(signal.SIGWINCH, on_winch)
    await link.send_resize(*_local_size(tty_out))
    forward = asyncio.create_task(_forward_output(link, out_q))
    inject = asyncio.create_task(_inject_input(link, runner))
    try:
        await closed.wait()
    finally:
        out_q.put_nowait(None)
        await forward
        inject.cancel()
        loop.remove_signal_handler(signal.SIGWINCH)
        if tty_in is not None:
            loop.remove_reader(tty_in)
    return await loop.run_in_executor(None, runner.wait)
