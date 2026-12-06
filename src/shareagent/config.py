from __future__ import annotations

import os
from dataclasses import dataclass


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(f"SHAREAGENT_{name}")
    return default if raw is None else int(raw)


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(f"SHAREAGENT_{name}")
    return default if raw is None else float(raw)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(f"SHAREAGENT_{name}")
    return default if raw is None else raw.lower() not in ("0", "false", "no", "off")


@dataclass(frozen=True)
class Config:
    max_online_members: int = 5
    max_text_chars: int = 500
    output_retention_bytes: int = 2 * 1024 * 1024
    idle_seconds: float = 3.0
    link_ttl_seconds: int = 24 * 3600
    db_path: str = "shareagent.db"
    relay_url: str = "http://127.0.0.1:8000"
    max_ws_frame_bytes: int = 256 * 1024
    replay_page_size: int = 500
    delivery_tick_seconds: float = 0.25
    require_approval: bool = True
    max_host_frame_bytes: int = 1024 * 1024
    fs_max_bytes: int = 100_000
    fs_max_entries: int = 5000
    fs_poll_seconds: float = 2.0
    fs_inflight_per_member: int = 8
    host_name: str = "Host"
    summary_dir: str = ".shareagent"

    @classmethod
    def from_env(cls) -> Config:
        base = cls()
        return cls(
            max_online_members=_env_int("MAX_MEMBERS", base.max_online_members),
            max_text_chars=_env_int("MAX_TEXT", base.max_text_chars),
            output_retention_bytes=_env_int("RETENTION", base.output_retention_bytes),
            idle_seconds=_env_float("IDLE_SECONDS", base.idle_seconds),
            link_ttl_seconds=_env_int("LINK_TTL", base.link_ttl_seconds),
            db_path=os.environ.get("SHAREAGENT_DB", base.db_path),
            relay_url=os.environ.get("SHAREAGENT_RELAY", base.relay_url),
            max_ws_frame_bytes=_env_int("MAX_FRAME", base.max_ws_frame_bytes),
            replay_page_size=_env_int("REPLAY_PAGE", base.replay_page_size),
            delivery_tick_seconds=_env_float("TICK_SECONDS", base.delivery_tick_seconds),
            require_approval=_env_bool("APPROVAL", base.require_approval),
            max_host_frame_bytes=_env_int("MAX_HOST_FRAME", base.max_host_frame_bytes),
            fs_max_bytes=_env_int("FS_MAX_BYTES", base.fs_max_bytes),
            fs_max_entries=_env_int("FS_MAX_ENTRIES", base.fs_max_entries),
            fs_poll_seconds=_env_float("FS_POLL_SECONDS", base.fs_poll_seconds),
            fs_inflight_per_member=_env_int("FS_INFLIGHT", base.fs_inflight_per_member),
            host_name=os.environ.get("SHAREAGENT_HOST_NAME", base.host_name),
        )
