from __future__ import annotations

from collections.abc import Callable
from typing import Any

from shareagent import protocol as p
from shareagent.config import Config
from shareagent.delivery import Clock, Delivery
from shareagent.errors import HostOffline, PermissionDenied
from shareagent.filebroker import FileBroker
from shareagent.hub import Room
from shareagent.members import OWNER_NAME, Member, Members
from shareagent.protocol import OWNER_ID, EventType, QueueAction
from shareagent.queue import Item, PromptQueue
from shareagent.store import Store

Handler = Callable[[str, Any], None]
SUBMIT_ROLES = {p.MemberRole.SUGGEST, p.MemberRole.COWRITE}


# Domain facade for one session. It owns the roster, queue and delivery, checks
# who may do what, and turns each accepted action into a persisted event plus a
# state broadcast. The transport only forwards validated messages here and
# reports the ShareAgentError subclasses this raises; a refused action changes
# no state and publishes nothing.
class Controller:
    def __init__(self, room: Room, store: Store, cfg: Config, clock: Clock) -> None:
        self.room, self._store = room, store
        self.members = Members(cfg)
        self.queue = PromptQueue()
        self.files = FileBroker(room, cfg)
        self.delivery = Delivery(self.queue, cfg, clock, room.write_to_host, self._on_sent)
        room.state_extra = self._state_extra
        self._handlers: dict[type, Handler] = {
            p.Chat: self._chat,
            p.QueueSubmit: self._submit,
            p.QueueDecide: self._decide,
            p.QueueWithdraw: self._withdraw,
            p.QueueReorder: self._reorder,
            p.DirectInput: self._input,
            p.SetPaused: self._pause,
            p.PassDriver: self._pass_driver,
            p.ReclaimDriver: self._reclaim,
            p.SetAutoAccept: self._auto_accept,
            p.SetRole: self._set_role,
            p.Kick: self._kick,
            p.FsRequest: self.files.request,
            p.Admit: self._admit,
            p.Deny: self._deny,
            p.Revoke: self._revoke,
            p.EndSession: self._end,
        }

    def _state_extra(self) -> dict[str, Any]:
        return {
            "members": self.members.snapshot(self.room.host_online),
            "driver": self.members.driver_id,
            "paused": self.delivery.paused,
        }

    def _name(self, mid: str) -> str:
        return OWNER_NAME if mid == OWNER_ID else self.members.get(mid).name

    def join(self, mid: str, key: str, name: str) -> Member:
        member = self.members.join(mid, key, name)
        if member.admitted and member.connections == 1:
            self.room.publish(EventType.PRESENCE, {"member_id": mid, "name": name, "online": True})
        self.room.broadcast_state()
        return member

    def leave(self, mid: str) -> None:
        was_driver = self.members.driver_id == mid
        if self.members.leave(mid):
            name = self.members.get(mid).name
            self.room.publish(EventType.PRESENCE, {"member_id": mid, "name": name, "online": False})
            if was_driver:
                self._driver_changed(mid, OWNER_ID)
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
        member = None if mid == OWNER_ID else self.members.get(mid)
        if member is not None and member.role not in SUBMIT_ROLES:
            raise PermissionDenied("your role cannot queue prompts")
        item = self.queue.submit(mid, self._name(mid), msg.text, msg.mode)
        self.room.publish(
            EventType.QUEUE_SUBMITTED,
            {
                "item_id": item.id,
                "author_id": mid,
                "author": item.author,
                "text": item.text,
                "mode": item.mode.value,
            },
        )
        if member is not None and member.auto_accept:
            self._accept(item.id, "auto", None, None)

    def _decide(self, mid: str, msg: p.QueueDecide) -> None:
        self.members.require_driver(mid)
        if msg.decision is p.Decision.ACCEPT:
            self._accept(msg.item_id, mid, msg.text, msg.mode)
        else:
            self.queue.reject(msg.item_id, msg.reason)
            self._decision(QueueAction.REJECT, msg.item_id, by=mid, reason=msg.reason)

    def _accept(self, item_id: int, by: str, text: str | None, mode: p.DeliveryMode | None) -> None:
        item = self.queue.accept(item_id, text, mode)
        self._decision(QueueAction.ACCEPT, item_id, by=by, text=item.text, mode=item.mode.value)
        self.delivery.tick()

    def _withdraw(self, mid: str, msg: p.QueueWithdraw) -> None:
        self.queue.withdraw(mid, msg.item_id)
        self._decision(QueueAction.WITHDRAW, msg.item_id, by=mid)

    def _reorder(self, mid: str, msg: p.QueueReorder) -> None:
        self.members.require_driver(mid)
        self.queue.reorder(msg.item_id, msg.position)
        self._decision(QueueAction.REORDER, msg.item_id, by=mid, position=msg.position)

    def _decision(self, action: QueueAction, item_id: int, **extra: Any) -> None:
        self.room.publish(
            EventType.QUEUE_DECISION, {"item_id": item_id, "action": action.value, **extra}
        )

    def _on_sent(self, item: Item) -> None:
        self.room.publish(EventType.QUEUE_SENT, {"item_id": item.id})

    def _input(self, mid: str, msg: p.DirectInput) -> None:
        self.members.require_driver(mid)
        if not self.room.host_online:
            raise HostOffline("host is offline")
        self.room.write_to_host(msg.data)

    def _pause(self, mid: str, msg: p.SetPaused) -> None:
        self.members.require_driver(mid)
        self.delivery.paused = msg.paused
        self.room.broadcast_state()
        self.delivery.tick()

    def _driver_changed(self, old: str, new: str) -> None:
        self.room.publish(
            EventType.DRIVER_CHANGE,
            {"from": old, "to": new, "to_name": self._name(new)},
        )
        self.room.broadcast_state()

    def _pass_driver(self, mid: str, msg: p.PassDriver) -> None:
        self.members.pass_driver(mid, msg.to)
        self._driver_changed(mid, msg.to)

    def _reclaim(self, mid: str, msg: p.ReclaimDriver) -> None:
        old = self.members.driver_id
        self.members.reclaim(mid)
        self._driver_changed(old, OWNER_ID)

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

    def _set_role(self, mid: str, msg: p.SetRole) -> None:
        self.members.require_owner(mid)
        self.members.set_role(msg.member_id, msg.role)
        self._role_event(msg.member_id)

    def _auto_accept(self, mid: str, msg: p.SetAutoAccept) -> None:
        self.members.require_driver(mid)
        self.members.set_auto_accept(msg.member_id, msg.enabled)
        self._role_event(msg.member_id)

    def _kick(self, mid: str, msg: p.Kick) -> None:
        self.members.require_owner(mid)
        name, was_driver = self._name(msg.member_id), self.members.driver_id == msg.member_id
        self.members.kick(msg.member_id)
        self.room.close_streams("removed by the owner", msg.member_id)
        self.room.publish(EventType.SYSTEM, {"text": f"{name} was removed"})
        if was_driver:
            self._driver_changed(msg.member_id, OWNER_ID)
        self.room.broadcast_state()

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
