from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from shareagent import protocol as p
from shareagent.config import Config
from shareagent.delivery import Clock, Delivery
from shareagent.errors import HostOffline, PermissionDenied
from shareagent.filebroker import FileBroker
from shareagent.hub import Frame, Room
from shareagent.members import Member, Members
from shareagent.protocol import OWNER_ID, EventType
from shareagent.queue import Item, PromptQueue
from shareagent.store import Store

Handler = Callable[[str, Any], None]


# Domain facade for one session. It owns the roster, queue and delivery, checks
# who may do what, and turns each accepted action into a persisted event plus a
# state broadcast. The transport only forwards validated messages here and
# reports the ShareAgentError subclasses this raises; a refused action changes
# no state and publishes nothing. The prompt queue is private: it is sent only
# to the owner and to co-writers, as a current snapshot rather than as events.
class Controller:
    def __init__(
        self, room: Room, store: Store, cfg: Config, clock: Clock, wall: Clock = time.time
    ) -> None:
        self.room, self._store, self._wall = room, store, wall
        self.members = Members(cfg)
        self.queue = PromptQueue()
        self.files = FileBroker(room, cfg)
        self.delivery = Delivery(self.queue, cfg, clock, room.write_to_host, self._on_sent)
        room.state_extra = self._state_extra
        room.private_frames = self._private_frames
        self._handlers: dict[type, Handler] = {
            p.Chat: self._chat,
            p.QueueSubmit: self._submit,
            p.QueueDecide: self._decide,
            p.QueueWithdraw: self._withdraw,
            p.SetAutoAccept: self._auto_accept,
            p.SetRole: self._set_role,
            p.Kick: self._kick,
            p.SaveSummary: self._save_summary,
            p.FsRequest: self.files.request,
            p.Admit: self._admit,
            p.Deny: self._deny,
            p.Revoke: self._revoke,
            p.EndSession: self._end,
        }

    def _state_extra(self) -> dict[str, Any]:
        return {
            "members": self.members.snapshot(self.room.host_online),
            "started_at": self._store.started_at(self.room.sid),
        }

    def _name(self, mid: str) -> str:
        return self.members.owner_name if mid == OWNER_ID else self.members.get(mid).name

    def _can_queue(self, mid: str) -> bool:
        if mid == OWNER_ID:
            return True
        member = self.members.get(mid)
        return member.admitted and member.role is p.MemberRole.COWRITE

    def _queue_frame(self, mid: str) -> Frame:
        items = self.queue.live() if self._can_queue(mid) else []
        return {
            "kind": "queue",
            "items": [
                {
                    "id": i.id,
                    "author_id": i.author_id,
                    "author": i.author,
                    "text": i.text,
                    "mode": i.mode.value,
                    "status": i.status.value,
                    "ts": i.ts,
                }
                for i in items
            ],
        }

    def _private_frames(self, mid: str | None) -> list[Frame]:
        if mid is None or (mid != OWNER_ID and mid not in self.members.ids()):
            return []
        return [self._queue_frame(mid)] if self._can_queue(mid) else []

    def _publish_queue(self) -> None:
        for mid in [OWNER_ID, *self.members.ids()]:
            if self._can_queue(mid):
                self.room.send_to(mid, self._queue_frame(mid))

    def join(self, mid: str, key: str, name: str) -> Member:
        member = self.members.join(mid, key, name)
        if member.admitted and member.connections == 1:
            self.room.publish(EventType.PRESENCE, {"member_id": mid, "name": name, "online": True})
        self.room.broadcast_state()
        return member

    def leave(self, mid: str) -> None:
        if self.members.leave(mid):
            name = self.members.get(mid).name
            self.room.publish(EventType.PRESENCE, {"member_id": mid, "name": name, "online": False})
        self.room.broadcast_state()

    def host_changed(self, online: bool) -> None:
        if not online:
            self.files.host_offline()
        self.delivery.host_online = online
        self.room.broadcast_state()

    def handle(self, mid: str, msg: p.GuestMessage) -> None:
        if not self.members.is_admitted(mid):
            raise PermissionDenied("waiting for the owner to let you in")
        self._handlers[type(msg)](mid, msg)

    def _chat(self, mid: str, msg: p.Chat) -> None:
        self.room.publish(
            EventType.CHAT, {"author_id": mid, "author": self._name(mid), "text": msg.text}
        )

    def _submit(self, mid: str, msg: p.QueueSubmit) -> None:
        if not self._can_queue(mid):
            raise PermissionDenied("only co-writers can queue prompts")
        item = self.queue.submit(mid, self._name(mid), msg.text, msg.mode)
        item.ts = self._wall()
        member = None if mid == OWNER_ID else self.members.get(mid)
        if member is None or member.auto_accept:
            self._accept(item.id, None, None)
        else:
            self._publish_queue()

    def _decide(self, mid: str, msg: p.QueueDecide) -> None:
        self.members.require_owner(mid)
        if msg.decision is p.Decision.ACCEPT:
            self._accept(msg.item_id, msg.text, msg.mode)
            return
        item = self.queue.reject(msg.item_id, msg.reason)
        why = f": {item.reason}" if item.reason else ""
        self.room.publish(EventType.SYSTEM, {"text": f"{item.author}'s prompt was declined{why}"})
        self._publish_queue()

    def _accept(self, item_id: int, text: str | None, mode: p.DeliveryMode | None) -> None:
        self.queue.accept(item_id, text, mode)
        self._publish_queue()
        self.delivery.tick()

    def _withdraw(self, mid: str, msg: p.QueueWithdraw) -> None:
        self.queue.withdraw(mid, msg.item_id)
        self._publish_queue()

    def _on_sent(self, item: Item) -> None:
        self.room.publish(
            EventType.PROMPT_SENT,
            {
                "author_id": item.author_id,
                "author": item.author,
                "text": item.text,
                "mode": item.mode.value,
            },
        )
        self._publish_queue()

    def _role_event(self, target: str) -> None:
        member = self.members.get(target)
        self.room.publish(
            EventType.ROLE_CHANGE,
            {
                "member_id": target,
                "name": member.name,
                "role": member.role.value,
                "auto_accept": member.auto_accept,
            },
        )
        self.room.broadcast_state()
        self.room.send_to(target, self._queue_frame(target))

    def _set_role(self, mid: str, msg: p.SetRole) -> None:
        self.members.require_owner(mid)
        self.members.set_role(msg.member_id, msg.role)
        self._role_event(msg.member_id)

    def _auto_accept(self, mid: str, msg: p.SetAutoAccept) -> None:
        self.members.require_owner(mid)
        self.members.set_auto_accept(msg.member_id, msg.enabled)
        self._role_event(msg.member_id)

    def _kick(self, mid: str, msg: p.Kick) -> None:
        self.members.require_owner(mid)
        name = self._name(msg.member_id)
        self.members.kick(msg.member_id)
        self.room.close_streams("removed by the owner", msg.member_id)
        self.room.publish(EventType.SYSTEM, {"text": f"{name} was removed"})
        self.room.broadcast_state()

    def _save_summary(self, mid: str, msg: p.SaveSummary) -> None:
        self.members.require_owner(mid)
        if not self.room.host_online:
            raise HostOffline("host is offline")
        self.room.host_outbox.put_nowait({"op": "save_summary", "data": msg.markdown})

    def summary_saved(self, msg: p.HostSaved) -> None:
        frame = {"kind": "saved", "ok": msg.ok, "path": msg.path, "error": msg.error}
        self.room.send_to(OWNER_ID, frame)

    def _admit(self, mid: str, msg: p.Admit) -> None:
        self.members.require_owner(mid)
        member = self.members.admit(msg.member_id)
        self.room.admit_streams(msg.member_id)
        if member.online:
            self.room.publish(
                EventType.PRESENCE, {"member_id": member.id, "name": member.name, "online": True}
            )
        self.room.broadcast_state()

    def _deny(self, mid: str, msg: p.Deny) -> None:
        self.members.require_owner(mid)
        self.members.kick(msg.member_id)
        self.room.close_streams("entry denied by the owner", msg.member_id)
        self.room.broadcast_state()

    def _revoke(self, mid: str, msg: p.Revoke) -> None:
        self.members.require_owner(mid)
        self._store.revoke(self.room.sid)
        self.room.publish(EventType.SYSTEM, {"text": "invite link revoked"})

    def _end(self, mid: str, msg: p.EndSession) -> None:
        self.members.require_owner(mid)
        self._store.end(self.room.sid)
        self.room.publish(EventType.SYSTEM, {"text": "session ended by the owner"})
        self.room.host_outbox.put_nowait({"op": "terminate"})
        self.room.close_streams("session ended")
