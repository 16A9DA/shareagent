from __future__ import annotations

import socket
import threading
import time
from dataclasses import dataclass

import uvicorn

from shareagent.config import Config
from shareagent.relay import create_app
from shareagent.store import Store
from shareagent.wrapper.client import SessionInfo

LOOPBACK = "127.0.0.1"
START_TIMEOUT_SECONDS = 10.0


@dataclass
class EmbeddedRelay:
    url: str
    port: int
    info: SessionInfo
    _server: uvicorn.Server
    _thread: threading.Thread

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=5)


# Runs a relay inside this process with one in-memory session. The listening
# socket is bound here and handed to uvicorn, so the chosen port cannot be
# taken by someone else between picking it and serving on it.
def start_embedded(cfg: Config, port: int = 0) -> EmbeddedRelay:
    store = Store(":memory:", cfg.output_retention_bytes)
    sid, host_token, guest_secret = store.create_session(cfg.link_ttl_seconds)
    sock = socket.socket()
    sock.bind((LOOPBACK, port))
    app = create_app(cfg, store, allow_create=False)
    server = uvicorn.Server(uvicorn.Config(app, log_level="critical"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while not server.started:
        if time.monotonic() > deadline or not thread.is_alive():
            raise RuntimeError("embedded relay failed to start")
        time.sleep(0.02)
    bound = sock.getsockname()[1]
    return EmbeddedRelay(
        f"http://{LOOPBACK}:{bound}",
        bound,
        SessionInfo(sid, host_token, guest_secret),
        server,
        thread,
    )
