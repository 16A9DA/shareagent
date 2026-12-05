from __future__ import annotations

import base64
import contextlib
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed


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
    def __init__(self, ws: ClientConnection) -> None:
        self._ws = ws
        self.terminated = False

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
                if msg.get("op") == "write" and isinstance(msg.get("data"), str):
                    yield msg["data"]


@contextlib.asynccontextmanager
async def open_link(relay_url: str, info: SessionInfo) -> AsyncIterator[RelayLink]:
    url = f"{_ws_url(relay_url)}/ws/host/{info.session_id}?token={info.host_token}"
    async with connect(url) as ws:
        yield RelayLink(ws)
