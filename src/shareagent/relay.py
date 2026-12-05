from __future__ import annotations

import asyncio
import contextlib
import logging
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from shareagent.config import Config
from shareagent.errors import InvalidMessage, ShareAgentError
from shareagent.hub import Room
from shareagent.protocol import EventType, HostOutput, HostResize, parse_host_message
from shareagent.store import Store

log = logging.getLogger("shareagent.relay")

WEB_DIR = Path(__file__).parent / "web"
CLOSE_REFUSED = 4401
CLOSE_HOST_EXISTS = 4409
CLOSE_OVERFLOW = 4408


class Rooms:
    def __init__(self, store: Store, cfg: Config) -> None:
        self._store, self._cfg = store, cfg
        self._rooms: dict[str, Room] = {}

    def get(self, sid: str) -> Room:
        if sid not in self._rooms:
            self._rooms[sid] = Room(sid, self._store, self._cfg)
        return self._rooms[sid]


async def _host_sender(ws: WebSocket, room: Room) -> None:
    while True:
        await ws.send_json(await room.host_outbox.get())


async def _host_loop(ws: WebSocket, room: Room) -> None:
    async for raw in ws.iter_text():
        try:
            msg = parse_host_message(raw, room.cfg)
        except InvalidMessage as exc:
            await ws.send_json({"kind": "error", "message": str(exc)})
            continue
        if isinstance(msg, HostOutput):
            room.publish(EventType.OUTPUT, {"data": msg.data})
        elif isinstance(msg, HostResize):
            room.cols, room.rows = msg.cols, msg.rows
            room.broadcast_state()


def _set_host_online(room: Room, online: bool) -> None:
    room.host_online = online
    room.publish(EventType.SYSTEM, {"text": "host online" if online else "host offline"})
    room.broadcast_state()


async def _pump(ws: WebSocket, room: Room, after: int) -> None:
    sub = room.subscribe()
    try:
        async for frame in room.frames(sub, after):
            await ws.send_json(frame)
        await ws.close(code=CLOSE_OVERFLOW)
    finally:
        room.unsubscribe(sub)


async def _drain(ws: WebSocket) -> None:
    async for _ in ws.iter_text():
        pass


def create_app(cfg: Config, store: Store) -> FastAPI:
    app = FastAPI()
    rooms = Rooms(store, cfg)
    app.state.rooms = rooms

    @app.get("/s/{sid}")
    def page(sid: str) -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

    @app.post("/api/sessions")
    def create_session() -> dict[str, str]:
        sid, host, guest = store.create_session(cfg.link_ttl_seconds)
        log.info("session created %s", sid)
        return {"session_id": sid, "host_token": host, "guest_secret": guest}

    @app.websocket("/ws/host/{sid}")
    async def host_ws(ws: WebSocket, sid: str, token: str = "") -> None:
        try:
            store.verify_host(sid, token)
        except ShareAgentError:
            await ws.close(code=CLOSE_REFUSED)
            return
        room = rooms.get(sid)
        if room.host_online:
            await ws.close(code=CLOSE_HOST_EXISTS)
            return
        await ws.accept()
        _set_host_online(room, True)
        sender = asyncio.create_task(_host_sender(ws, room))
        try:
            await _host_loop(ws, room)
        except WebSocketDisconnect:
            log.info("host disconnected %s", sid)
        finally:
            sender.cancel()
            _set_host_online(room, False)

    @app.websocket("/ws/guest/{sid}")
    async def guest_ws(ws: WebSocket, sid: str, secret: str = "", after: int = 0) -> None:
        try:
            store.verify_guest(sid, secret)
        except ShareAgentError:
            await ws.close(code=CLOSE_REFUSED)
            return
        await ws.accept()
        pump = asyncio.create_task(_pump(ws, rooms.get(sid), max(after, 0)))
        try:
            await _drain(ws)
        except WebSocketDisconnect:
            pass
        finally:
            pump.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await pump

    return app
