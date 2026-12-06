from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Any

from shareagent.config import Config
from shareagent.protocol import EventType
from shareagent.store import Event, Store

Frame = dict[str, Any]


class Subscriber:
    def __init__(self, limit: int, member_id: str | None, admitted: bool) -> None:
        self.queue: asyncio.Queue[Frame] = asyncio.Queue(maxsize=limit)
        self.member_id = member_id
        self.admitted = admitted
        self.overflowed = False


class Room:
    QUEUE_LIMIT = 1000

    def __init__(self, sid: str, store: Store, cfg: Config) -> None:
        self.sid = sid
        self.cfg = cfg
        self.host_online = False
        self.cols = 80
        self.rows = 24
        self._store = store
        self._subs: set[Subscriber] = set()
        self.host_outbox: asyncio.Queue[Frame] = asyncio.Queue()
        self.state_extra: Callable[[], Frame] = dict
        self.private_frames: Callable[[str | None], list[Frame]] = lambda _mid: []

    def subscribe(self, member_id: str | None = None, admitted: bool = True) -> Subscriber:
        sub = Subscriber(self.QUEUE_LIMIT, member_id, admitted)
        self._subs.add(sub)
        return sub

    def unsubscribe(self, sub: Subscriber) -> None:
        self._subs.discard(sub)

    # Append and fan-out run without awaiting, so no other coroutine can
    # interleave and every subscriber queue receives events in seq order.
    def publish(self, etype: EventType, data: dict[str, Any]) -> Event:
        event = self._store.append(self.sid, etype, data)
        self._broadcast(event.to_wire())
        return event

    def write_to_host(self, text: str) -> None:
        self.host_outbox.put_nowait({"op": "write", "data": text})

    def state(self) -> Frame:
        return {
            "kind": "state",
            "host_online": self.host_online,
            "cols": self.cols,
            "rows": self.rows,
            **self.state_extra(),
        }

    def broadcast_state(self) -> None:
        self._broadcast(self.state())

    # Lets a waiting member's stream proceed; their history replays from the log
    # once the stream sees the admitted marker.
    def admit_streams(self, member_id: str) -> None:
        for sub in self._subs:
            if sub.member_id == member_id:
                sub.admitted = True
                self._offer(sub, {"kind": "admitted"})

    # Ends the stream of one member's connections (or everyone's when member_id
    # is None) after delivering a closed frame that carries the reason.
    def close_streams(self, reason: str, member_id: str | None = None) -> None:
        frame = {"kind": "closed", "reason": reason}
        for sub in self._subs:
            if member_id is None or sub.member_id == member_id:
                self._offer(sub, frame)

    # A subscriber whose queue is full is flagged instead of blocking the
    # publisher; the transport closes it and the client reconnects from lastSeq.
    def send_to(self, member_id: str, frame: Frame) -> None:
        for sub in self._subs:
            if sub.member_id == member_id and sub.admitted:
                self._offer(sub, frame)

    def broadcast(self, frame: Frame) -> None:
        self._broadcast(frame)

    def _broadcast(self, frame: Frame) -> None:
        for sub in self._subs:
            if sub.admitted:
                self._offer(sub, frame)

    def _offer(self, sub: Subscriber, frame: Frame) -> None:
        try:
            sub.queue.put_nowait(frame)
        except asyncio.QueueFull:
            sub.overflowed = True

    # The subscriber must already be registered: history is read after
    # subscribing, and queued events at or below the last replayed seq are
    # dropped, so nothing is missed or sent twice.
    async def frames(self, sub: Subscriber, after: int) -> AsyncIterator[Frame]:
        while not sub.admitted:
            yield {"kind": "waiting"}
            frame = await sub.queue.get()
            if frame["kind"] == "closed":
                yield frame
                return
        yield self.state()
        for frame in self.private_frames(sub.member_id):
            yield frame
        last = after
        while True:
            page = self._store.events_after(self.sid, last, self.cfg.replay_page_size)
            if not page:
                break
            for event in page:
                last = event.seq
                yield event.to_wire()
        while not sub.overflowed:
            frame = await sub.queue.get()
            if frame["kind"] == "admitted":
                continue
            if frame["kind"] == "event":
                if frame["seq"] <= last:
                    continue
                last = frame["seq"]
            yield frame
            if frame["kind"] == "closed":
                return
