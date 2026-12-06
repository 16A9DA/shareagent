from __future__ import annotations

import asyncio
import contextlib
import logging

from fastapi import WebSocket, WebSocketDisconnect

from shareagent.controller import Controller
from shareagent.errors import InvalidMessage, ShareAgentError
from shareagent.protocol import (
    OWNER_ID,
    EventType,
    HostFsChanged,
    HostFsReply,
    HostOutput,
    HostResize,
    HostSaved,
    parse_guest_message,
    parse_host_message,
)

log = logging.getLogger("shareagent.transport")

CLOSE_REFUSED = 4401
CLOSE_DENIED = 4403
CLOSE_OVERFLOW = 4408
CLOSE_HOST_EXISTS = 4409
CLOSE_ENDED = 4410


async def _error(ws: WebSocket, exc: ShareAgentError) -> None:
    await ws.send_json({"kind": "error", "message": str(exc)})


async def _host_sender(ws: WebSocket, ctl: Controller) -> None:
    while True:
        await ws.send_json(await ctl.room.host_outbox.get())


async def _ticker(ctl: Controller, interval: float) -> None:
    while True:
        await asyncio.sleep(interval)
        ctl.delivery.tick()


async def _host_loop(ws: WebSocket, ctl: Controller) -> None:
    room = ctl.room
    async for raw in ws.iter_text():
        try:
            msg = parse_host_message(raw, room.cfg)
        except InvalidMessage as exc:
            await _error(ws, exc)
            continue
        if isinstance(msg, HostOutput):
            ctl.delivery.note_output()
            room.publish(EventType.OUTPUT, {"data": msg.data})
        elif isinstance(msg, HostFsReply):
            ctl.files.reply(msg)
        elif isinstance(msg, HostFsChanged):
            room.broadcast({"kind": "fs_changed"})
        elif isinstance(msg, HostSaved):
            ctl.summary_saved(msg)
        elif isinstance(msg, HostResize):
            room.cols, room.rows = msg.cols, msg.rows
            room.broadcast_state()


def _set_host(ctl: Controller, online: bool) -> None:
    ctl.room.host_online = online
    ctl.room.publish(EventType.SYSTEM, {"text": "host online" if online else "host offline"})
    ctl.host_changed(online)


# The wrapper's connection is the owner. While it is connected the relay
# forwards owner-approved text to it and ticks the delivery clock; when it
# drops, "host offline" is published because the agent died with the wrapper.
async def host_session(ws: WebSocket, ctl: Controller) -> None:
    await ws.accept()
    _set_host(ctl, True)
    tasks = [
        asyncio.create_task(_host_sender(ws, ctl)),
        asyncio.create_task(_ticker(ctl, ctl.room.cfg.delivery_tick_seconds)),
    ]
    try:
        await _host_loop(ws, ctl)
    except WebSocketDisconnect:
        log.info("host disconnected %s", ctl.room.sid)
    finally:
        for task in tasks:
            task.cancel()
        _set_host(ctl, False)


async def _pump(ws: WebSocket, ctl: Controller, mid: str, after: int) -> None:
    room = ctl.room
    sub = room.subscribe(mid, ctl.members.is_admitted(mid))
    try:
        async for frame in room.frames(sub, after):
            await ws.send_json(frame)
        await ws.close(code=CLOSE_OVERFLOW if sub.overflowed else CLOSE_ENDED)
    finally:
        room.unsubscribe(sub)


async def _receive(ws: WebSocket, ctl: Controller, mid: str) -> None:
    async for raw in ws.iter_text():
        try:
            ctl.handle(mid, parse_guest_message(raw, ctl.room.cfg))
        except ShareAgentError as exc:
            await _error(ws, exc)


# Refusals after the handshake carry a reason frame so the page can explain
# itself; a close before accept would reach the browser as a bare HTTP 403.
async def refuse(ws: WebSocket, reason: str) -> None:
    await ws.accept()
    await ws.send_json({"kind": "closed", "reason": reason})
    await ws.close(code=CLOSE_DENIED)


async def guest_session(ws: WebSocket, ctl: Controller, mid: str, after: int) -> None:
    await ws.accept()
    pump = asyncio.create_task(_pump(ws, ctl, mid, after))
    try:
        await _receive(ws, ctl, mid)
    except WebSocketDisconnect:
        pass
    finally:
        pump.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await pump
        if mid != OWNER_ID:
            ctl.leave(mid)
