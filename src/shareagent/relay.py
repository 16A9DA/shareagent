from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request, Response, WebSocket
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from shareagent import transport
from shareagent.config import Config
from shareagent.controller import Controller
from shareagent.delivery import Clock
from shareagent.errors import ShareAgentError
from shareagent.hub import Room
from shareagent.protocol import OWNER_ID, validate_identity
from shareagent.store import Store

log = logging.getLogger("shareagent.relay")

WEB_DIR = Path(__file__).parent / "web"
CDN = "https://cdn.jsdelivr.net"
# xterm.js comes from the CDN with integrity hashes; everything else is served
# by the relay itself. xterm sets inline styles, hence style-src 'unsafe-inline'.
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        f"default-src 'self'; script-src 'self' {CDN}; style-src 'self' 'unsafe-inline' {CDN}; "
        "img-src 'self' data:; connect-src 'self' ws: wss:; font-src 'self' data:; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


class Rooms:
    def __init__(self, store: Store, cfg: Config, clock: Clock) -> None:
        self._store, self._cfg, self._clock = store, cfg, clock
        self._controllers: dict[str, Controller] = {}

    def get(self, sid: str) -> Controller:
        if sid not in self._controllers:
            room = Room(sid, self._store, self._cfg)
            self._controllers[sid] = Controller(room, self._store, self._cfg, self._clock)
        return self._controllers[sid]


def create_app(
    cfg: Config, store: Store, clock: Clock = time.monotonic, allow_create: bool = True
) -> FastAPI:
    app = FastAPI()
    rooms = Rooms(store, cfg, clock)
    app.state.rooms = rooms

    @app.middleware("http")
    async def security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response

    @app.get("/")
    def landing() -> FileResponse:
        return FileResponse(WEB_DIR / "landing.html")

    @app.get("/s/{sid}")
    def page(sid: str) -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

    # An embedded relay is reachable through a public tunnel, so it never
    # exposes session creation; its one session is made in-process.
    if allow_create:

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
            await ws.close(code=transport.CLOSE_REFUSED)
            return
        ctl = rooms.get(sid)
        if ctl.room.host_online:
            await ws.close(code=transport.CLOSE_HOST_EXISTS)
            return
        await transport.host_session(ws, ctl)

    # Browser identity: mid is the public member id, key proves ownership of
    # it. The owner's browser skips both and presents the host token instead.
    @app.websocket("/ws/guest/{sid}")
    async def guest_ws(
        ws: WebSocket,
        sid: str,
        secret: str = "",
        owner_token: str = "",
        mid: str = "",
        key: str = "",
        name: str = "",
        after: int = 0,
    ) -> None:
        try:
            if owner_token:
                store.verify_host(sid, owner_token)
            else:
                store.verify_guest(sid, secret)
        except ShareAgentError:
            await ws.close(code=transport.CLOSE_REFUSED)
            return
        ctl = rooms.get(sid)
        try:
            if owner_token:
                mid = OWNER_ID
            else:
                ident = validate_identity(mid, key, name)
                ctl.join(*ident)
        except ShareAgentError as exc:
            await transport.refuse(ws, str(exc))
            return
        await transport.guest_session(ws, ctl, mid, max(after, 0))

    return app


def app_from_env() -> FastAPI:
    cfg = Config.from_env()
    return create_app(cfg, Store(cfg.db_path, cfg.output_retention_bytes))
