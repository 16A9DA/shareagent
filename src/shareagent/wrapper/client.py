from __future__ import annotations

import asyncio
import base64
import contextlib
import json
from collections.abc import AsyncIterator, Coroutine
from dataclasses import dataclass
from typing import Any

import httpx
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed

from shareagent.wrapper.fs import FsService


@dataclass(frozen=True)
class SessionInfo:
    session_id: str
    host_token: str
    guest_secret: str


def _ws_url(relay_url: str) -> str:
    return relay_url.replace("https://", "wss://", 1).replace("http://", "ws://", 1)


async def create_session(relay_url: str) -> SessionInfo:
    async with httpx.AsyncClient(base_url=relay_url) as http:
        res = await http.post("/api/sessions")
        res.raise_for_status()
        return SessionInfo(**res.json())


class RelayLink:
    def __init__(self, ws: ClientConnection, fs: FsService | None = None) -> None:
        self._ws = ws
        self._fs = fs
        self._tasks: set[asyncio.Task[None]] = set()
        self.terminated = False

    def _spawn(self, work: Coroutine[Any, Any, None]) -> None:
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def send_fs_changed(self) -> None:
        await self._ws.send(json.dumps({"op": "fs_changed"}))

    async def _answer_fs(self, msg: dict[str, object]) -> None:
        assert self._fs is not None  # noqa: S101
        path = msg.get("path")
        result = await self._fs.answer(
            str(msg.get("action")), path if isinstance(path, str) else None
        )
        with contextlib.suppress(ConnectionClosed):
            await self._ws.send(json.dumps({"op": "fs_reply", "req": msg.get("req"), **result}))

    async def _save_summary(self, markdown: str) -> None:
        assert self._fs is not None  # noqa: S101
        result = await self._fs.save_summary(markdown)
        with contextlib.suppress(ConnectionClosed):
            await self._ws.send(json.dumps({"op": "saved", **result}))

    async def send_output(self, data: bytes) -> None:
        payload = {"op": "output", "data": base64.b64encode(data).decode()}
        await self._ws.send(json.dumps(payload))

    async def send_resize(self, cols: int, rows: int) -> None:
        await self._ws.send(json.dumps({"op": "resize", "cols": cols, "rows": rows}))

    # Yields the text of each write command the relay forwards; other frames
    # (errors from the relay) are ignored. Ends when the relay disconnects.
    async def incoming(self) -> AsyncIterator[str]:
        with contextlib.suppress(ConnectionClosed):
            async for raw in self._ws:
                msg = json.loads(raw)
                if msg.get("op") == "terminate":
                    self.terminated = True
                    return
                if msg.get("op") == "fs" and self._fs is not None:
                    self._spawn(self._answer_fs(msg))
                    continue
                if msg.get("op") == "save_summary" and isinstance(msg.get("data"), str):
                    self._spawn(self._save_summary(msg["data"]))
                    continue
                if msg.get("op") == "write" and isinstance(msg.get("data"), str):
                    yield msg["data"]


@contextlib.asynccontextmanager
async def open_link(
    relay_url: str, info: SessionInfo, fs: FsService | None = None
) -> AsyncIterator[RelayLink]:
    url = f"{_ws_url(relay_url)}/ws/host/{info.session_id}?token={info.host_token}"
    async with connect(url, max_size=None) as ws:
        link = RelayLink(ws, fs)
        watcher = asyncio.create_task(fs.watch(link.send_fs_changed)) if fs else None
        try:
            yield link
        finally:
            if watcher:
                watcher.cancel()
