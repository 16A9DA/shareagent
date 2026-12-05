from __future__ import annotations

import base64
import binascii
import json
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from shareagent.config import Config
from shareagent.errors import InvalidMessage

OWNER_ID = "owner"
_ID = Annotated[str, Field(pattern=r"^[0-9a-z]{1,64}$")]


class MemberRole(StrEnum):
    WATCH = "watch"
    SUGGEST = "suggest"
    COWRITE = "cowrite"


class QueueStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    SENT = "sent"
    WITHDRAWN = "withdrawn"


class DeliveryMode(StrEnum):
    NOW = "now"
    IDLE = "idle"


class Decision(StrEnum):
    ACCEPT = "accept"
    REJECT = "reject"


class QueueAction(StrEnum):
    ACCEPT = "accept"
    REJECT = "reject"
    WITHDRAW = "withdraw"
    REORDER = "reorder"


class EventType(StrEnum):
    OUTPUT = "output"
    CHAT = "chat"
    QUEUE_SUBMITTED = "queue_submitted"
    QUEUE_DECISION = "queue_decision"
    QUEUE_SENT = "queue_sent"
    ROLE_CHANGE = "role_change"
    DRIVER_CHANGE = "driver_change"
    PRESENCE = "presence"
    SYSTEM = "system"


class _Msg(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Chat(_Msg):
    op: Literal["chat"]
    text: str = Field(min_length=1)


class QueueSubmit(_Msg):
    op: Literal["queue_submit"]
    text: str = Field(min_length=1)
    mode: DeliveryMode = DeliveryMode.IDLE


class QueueDecide(_Msg):
    op: Literal["queue_decide"]
    item_id: int = Field(ge=1)
    decision: Decision
    reason: str | None = None
    text: str | None = Field(default=None, min_length=1)
    mode: DeliveryMode | None = None


class QueueWithdraw(_Msg):
    op: Literal["queue_withdraw"]
    item_id: int = Field(ge=1)


class QueueReorder(_Msg):
    op: Literal["queue_reorder"]
    item_id: int = Field(ge=1)
    position: int = Field(ge=0)


class DirectInput(_Msg):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    op: Literal["input"]
    data: str = Field(min_length=1)


class SetPaused(_Msg):
    op: Literal["pause"]
    paused: bool


class PassDriver(_Msg):
    op: Literal["pass_driver"]
    to: _ID


class ReclaimDriver(_Msg):
    op: Literal["reclaim_driver"]


class SetRole(_Msg):
    op: Literal["set_role"]
    member_id: _ID
    role: MemberRole


class SetAutoAccept(_Msg):
    op: Literal["set_autoaccept"]
    member_id: _ID
    enabled: bool


class Kick(_Msg):
    op: Literal["kick"]
    member_id: _ID


class Admit(_Msg):
    op: Literal["admit"]
    member_id: _ID


class Deny(_Msg):
    op: Literal["deny"]
    member_id: _ID


class Revoke(_Msg):
    op: Literal["revoke"]


class EndSession(_Msg):
    op: Literal["end_session"]


class FsRequest(_Msg):
    op: Literal["fs"]
    req: int = Field(ge=1, le=2_000_000_000)
    action: Literal["list", "changes", "read", "diff"]
    path: str | None = Field(default=None, min_length=1, max_length=1024)


class HostFsReply(_Msg):
    op: Literal["fs_reply"]
    req: str = Field(pattern=r"^[0-9a-z]{1,64}\|[0-9]{1,10}$")
    ok: bool
    data: Any = None
    error: str | None = Field(default=None, max_length=300)


class HostFsChanged(_Msg):
    op: Literal["fs_changed"]


class HostOutput(_Msg):
    op: Literal["output"]
    data: str = Field(min_length=1)


class HostResize(_Msg):
    op: Literal["resize"]
    cols: int = Field(ge=1, le=1000)
    rows: int = Field(ge=1, le=1000)


GuestMessage = (
    Chat
    | QueueSubmit
    | QueueDecide
    | QueueWithdraw
    | QueueReorder
    | DirectInput
    | SetPaused
    | PassDriver
    | ReclaimDriver
    | SetRole
    | SetAutoAccept
    | Kick
    | FsRequest
    | Admit
    | Deny
    | Revoke
    | EndSession
)
HostMessage = HostOutput | HostResize | HostFsReply | HostFsChanged

_GUEST = TypeAdapter(Annotated[GuestMessage, Field(discriminator="op")])
_HOST = TypeAdapter(Annotated[HostMessage, Field(discriminator="op")])


def _load(raw: str | bytes, adapter: TypeAdapter[Any], limit: int, max_text: int) -> Any:
    if len(raw) > limit:
        raise InvalidMessage("message too large")
    try:
        msg = adapter.validate_python(json.loads(raw))
    except (ValueError, ValidationError) as exc:
        raise InvalidMessage("malformed message") from exc
    for field in ("text", "reason"):
        value = getattr(msg, field, None)
        if value is not None and len(value) > max_text:
            raise InvalidMessage(f"{field} exceeds {max_text} chars")
    return msg


def parse_guest_message(raw: str | bytes, cfg: Config) -> GuestMessage:
    msg: GuestMessage = _load(raw, _GUEST, cfg.max_ws_frame_bytes, cfg.max_text_chars)
    if isinstance(msg, DirectInput) and len(msg.data.encode()) > cfg.max_input_bytes:
        raise InvalidMessage("input too large")
    return msg


def parse_host_message(raw: str | bytes, cfg: Config) -> HostMessage:
    msg: HostMessage = _load(raw, _HOST, cfg.max_host_frame_bytes, cfg.max_text_chars)
    if isinstance(msg, HostOutput):
        try:
            base64.b64decode(msg.data, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise InvalidMessage("output is not valid base64") from exc
    return msg


_IDENT = TypeAdapter(Annotated[str, Field(pattern=r"^[0-9a-z]{8,64}$")])
NAME_MAX = 32


# Guest identity arrives in the URL: a public id, a private key proving
# ownership of that id, and a display name. All three are checked here.
def validate_identity(mid: str, key: str, name: str) -> tuple[str, str, str]:
    try:
        _IDENT.validate_python(mid)
        _IDENT.validate_python(key)
    except ValidationError as exc:
        raise InvalidMessage("bad member id or key") from exc
    clean = " ".join(name.split())[:NAME_MAX] or f"guest-{mid[:4]}"
    return mid, key, clean
