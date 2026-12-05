from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from typing import Any

from shareagent.config import Config
from shareagent.errors import BadCredentials, PermissionDenied, RoomFull, UnknownTarget
from shareagent.protocol import OWNER_ID, MemberRole

OWNER_NAME = "Host"


@dataclass
class Member:
    id: str
    name: str
    key_hash: str
    role: MemberRole = MemberRole.WATCH
    auto_accept: bool = False
    admitted: bool = True
    connections: int = 0

    @property
    def online(self) -> bool:
        return self.connections > 0


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


# Roster and driver seat. The owner is implicit and never stored: it cannot be
# kicked, re-roled, or displaced, and it always holds the right to reclaim the
# driver seat. Guests are identified by a public id plus a private key, so
# knowing another member's id (it appears in the roster) does not allow
# impersonating them.
class Members:
    def __init__(self, cfg: Config) -> None:
        self._cfg = cfg
        self._guests: dict[str, Member] = {}
        self._banned: set[str] = set()
        self.driver_id = OWNER_ID

    def get(self, mid: str) -> Member:
        if mid not in self._guests:
            raise UnknownTarget("no such member")
        return self._guests[mid]

    def _online_guests(self) -> int:
        return sum(1 for g in self._guests.values() if g.online and g.admitted)

    # The owner occupies one of the online slots, so guests get cap - 1. A
    # refused newcomer is never added to the roster.
    def join(self, mid: str, key: str, name: str) -> Member:
        if mid in self._banned:
            raise PermissionDenied("removed by the owner")
        member = self._guests.get(mid)
        if member is not None and not hmac.compare_digest(member.key_hash, _hash(key)):
            raise BadCredentials("member key mismatch")
        admitted = member.admitted if member else not self._cfg.require_approval
        if admitted and (member is None or not member.online) and self._room_is_full():
            raise RoomFull("room is full")
        if member is None:
            member = self._guests[mid] = Member(mid, name, _hash(key), admitted=admitted)
        member.name = name
        member.connections += 1
        return member

    def _room_is_full(self) -> bool:
        return self._online_guests() >= self._cfg.max_online_members - 1

    # Returns True when the member just went offline.
    def leave(self, mid: str) -> bool:
        member = self._guests.get(mid)
        if member is None:
            return False
        member.connections = max(0, member.connections - 1)
        if member.online:
            return False
        if not member.admitted:
            del self._guests[mid]
            return False
        if self.driver_id == mid:
            self.driver_id = OWNER_ID
        return True

    def admit(self, target: str) -> Member:
        member = self.get(target)
        if not member.admitted:
            if self._room_is_full():
                raise RoomFull("room is full")
            member.admitted = True
        return member

    def is_admitted(self, mid: str) -> bool:
        return mid == OWNER_ID or self.get(mid).admitted

    def require_owner(self, mid: str) -> None:
        if mid != OWNER_ID:
            raise PermissionDenied("owner only")

    def require_driver(self, mid: str) -> None:
        if mid != self.driver_id:
            raise PermissionDenied("only the driver can do that")

    def set_role(self, target: str, role: MemberRole) -> None:
        member = self.get(target)
        member.role = role
        if role is not MemberRole.COWRITE:
            member.auto_accept = False

    def set_auto_accept(self, target: str, enabled: bool) -> None:
        member = self.get(target)
        if member.role is not MemberRole.COWRITE:
            raise PermissionDenied("auto-accept needs the cowrite role")
        member.auto_accept = enabled

    def kick(self, target: str) -> None:
        if target == OWNER_ID:
            raise PermissionDenied("the owner cannot be removed")
        self.get(target)
        self._banned.add(target)
        self._guests.pop(target)
        if self.driver_id == target:
            self.driver_id = OWNER_ID

    def pass_driver(self, by: str, to: str) -> None:
        self.require_driver(by)
        if to == by:
            raise PermissionDenied("already the driver")
        if to != OWNER_ID and not (self.get(to).online and self.get(to).admitted):
            raise UnknownTarget("target is not online")
        self.driver_id = to

    def reclaim(self, by: str) -> None:
        self.require_owner(by)
        self.driver_id = OWNER_ID

    def snapshot(self, host_online: bool) -> list[dict[str, Any]]:
        owner = {
            "id": OWNER_ID,
            "name": OWNER_NAME,
            "role": "owner",
            "online": host_online,
            "admitted": True,
        }
        guests = [
            {
                "id": g.id,
                "name": g.name,
                "role": g.role.value,
                "online": g.online and g.admitted,
                "admitted": g.admitted,
                "auto_accept": g.auto_accept,
            }
            for g in self._guests.values()
        ]
        return [owner, *guests]
