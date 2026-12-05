# Wire protocol: enums and validated inbound message models.
#
# Every byte that crosses the WebSocket is untrusted. Parsing into typed models
# at the boundary lets the rest of the code trust its inputs, and enums make
# invalid roles, statuses, and event types unrepresentable.
# parse_guest_message and parse_host_message are the only entry points; they
# raise InvalidMessage and never return partially valid data.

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


# Capability tier the owner assigns to a guest.
class MemberRole(StrEnum):
    WATCH = "watch"
    SUGGEST = "suggest"
    COWRITE = "cowrite"


# Lifecycle states of a queued prompt.
class QueueStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    SENT = "sent"
    WITHDRAWN = "withdrawn"


# When an accepted prompt is written to the agent.
class DeliveryMode(StrEnum):
    NOW = "now"
    IDLE = "idle"


# The driver's verdict on a pending prompt.
class Decision(StrEnum):
    ACCEPT = "accept"
    REJECT = "reject"


# Persisted event kinds; each gets a seq in the session log.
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


# Person-to-person chat line; never reaches the agent.
class Chat(_Msg):
    op: Literal["chat"]
    text: str = Field(min_length=1)


# A prompt proposed for the agent.
class QueueSubmit(_Msg):
    op: Literal["queue_submit"]
    text: str = Field(min_length=1)
    mode: DeliveryMode = DeliveryMode.IDLE


# Driver verdict; text and mode carry an edit-then-accept.
class QueueDecide(_Msg):
    op: Literal["queue_decide"]
    item_id: int = Field(ge=1)
    decision: Decision
    reason: str | None = None
    text: str | None = Field(default=None, min_length=1)
    mode: DeliveryMode | None = None


# Author retracts a pending prompt.
class QueueWithdraw(_Msg):
    op: Literal["queue_withdraw"]
    item_id: int = Field(ge=1)


# Driver moves a pending prompt to a zero-based position among pending items.
class QueueReorder(_Msg):
    op: Literal["queue_reorder"]
    item_id: int = Field(ge=1)
    position: int = Field(ge=0)


# Driver keystrokes sent straight to the agent; whitespace is significant here.
class DirectInput(_Msg):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    op: Literal["input"]
    data: str = Field(min_length=1)


# Driver pauses or resumes queue delivery.
class SetPaused(_Msg):
    op: Literal["pause"]
    paused: bool


# Driver hands control to another online member.
class PassDriver(_Msg):
    op: Literal["pass_driver"]
    to: _ID


# Owner takes the driver seat back.
class ReclaimDriver(_Msg):
    op: Literal["reclaim_driver"]


# Owner assigns a member role.
class SetRole(_Msg):
    op: Literal["set_role"]
    member_id: _ID
    role: MemberRole


# Driver toggles auto-accept for a cowrite member.
class SetAutoAccept(_Msg):
    op: Literal["set_autoaccept"]
    member_id: _ID
    enabled: bool


# Owner removes a member.
class Kick(_Msg):
    op: Literal["kick"]
    member_id: _ID


# Owner invalidates the invite link.
class Revoke(_Msg):
    op: Literal["revoke"]


# Owner terminates the session.
class EndSession(_Msg):
    op: Literal["end_session"]


# Raw PTY bytes from the wrapper, base64 encoded.
class HostOutput(_Msg):
    op: Literal["output"]
    data: str = Field(min_length=1)


# Host terminal size after a SIGWINCH.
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
    | Revoke
    | EndSession
)
HostMessage = HostOutput | HostResize

_GUEST = TypeAdapter(Annotated[GuestMessage, Field(discriminator="op")])
_HOST = TypeAdapter(Annotated[HostMessage, Field(discriminator="op")])


def _load(raw: str | bytes, adapter: TypeAdapter[Any], cfg: Config) -> Any:
    if len(raw) > cfg.max_ws_frame_bytes:
        raise InvalidMessage("message too large")
    try:
        msg = adapter.validate_python(json.loads(raw))
    except (ValueError, ValidationError) as exc:
        raise InvalidMessage("malformed message") from exc
    for field in ("text", "reason"):
        value = getattr(msg, field, None)
        if value is not None and len(value) > cfg.max_text_chars:
            raise InvalidMessage(f"{field} exceeds {cfg.max_text_chars} chars")
    return msg


# Validates a browser message; raises InvalidMessage on any violation.
def parse_guest_message(raw: str | bytes, cfg: Config) -> GuestMessage:
    msg: GuestMessage = _load(raw, _GUEST, cfg)
    if isinstance(msg, DirectInput) and len(msg.data.encode()) > cfg.max_input_bytes:
        raise InvalidMessage("input too large")
    return msg


# Validates a wrapper message, including base64 decodability of output.
def parse_host_message(raw: str | bytes, cfg: Config) -> HostMessage:
    msg: HostMessage = _load(raw, _HOST, cfg)
    if isinstance(msg, HostOutput):
        try:
            base64.b64decode(msg.data, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise InvalidMessage("output is not valid base64") from exc
    return msg
