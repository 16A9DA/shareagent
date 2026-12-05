from __future__ import annotations

from shareagent import protocol as p
from shareagent.config import Config
from shareagent.errors import HostOffline, PermissionDenied
from shareagent.hub import Room

SEPARATOR = "|"


# Carries file requests from a member to the host and the answer back to that
# member alone. The member id travels inside the request token, so the relay
# keeps no per-request table; it only counts requests in flight per member so
# one person cannot queue unbounded work on the host's machine.
class FileBroker:
    def __init__(self, room: Room, cfg: Config) -> None:
        self._room, self._cfg = room, cfg
        self._inflight: dict[str, int] = {}

    def request(self, mid: str, msg: p.FsRequest) -> None:
        if not self._room.host_online:
            raise HostOffline("host is offline")
        if self._inflight.get(mid, 0) >= self._cfg.fs_inflight_per_member:
            raise PermissionDenied("too many file requests, wait a moment")
        self._inflight[mid] = self._inflight.get(mid, 0) + 1
        self._room.host_outbox.put_nowait(
            {
                "op": "fs",
                "req": f"{mid}{SEPARATOR}{msg.req}",
                "action": msg.action,
                "path": msg.path,
            }
        )

    def reply(self, msg: p.HostFsReply) -> None:
        mid, _, client_req = msg.req.partition(SEPARATOR)
        self._inflight[mid] = max(0, self._inflight.get(mid, 0) - 1)
        frame = {"kind": "fs", "req": int(client_req), "ok": msg.ok}
        frame.update({"data": msg.data} if msg.ok else {"error": msg.error or "failed"})
        self._room.send_to(mid, frame)

    def host_offline(self) -> None:
        self._inflight.clear()
