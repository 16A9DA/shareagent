# Central configuration.
#
# Every limit and tunable lives here so no module carries magic numbers. Each
# value can be overridden with a SHAREAGENT_* environment variable; the dataclass
# is frozen so a loaded config cannot drift while the process runs.

from __future__ import annotations

import os
from dataclasses import dataclass


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(f"SHAREAGENT_{name}")
    return default if raw is None else int(raw)


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(f"SHAREAGENT_{name}")
    return default if raw is None else float(raw)


# Immutable settings for the relay and wrapper.
@dataclass(frozen=True)
class Config:
    max_online_members: int = 5
    max_text_chars: int = 500
    max_input_bytes: int = 4096
    output_retention_bytes: int = 2 * 1024 * 1024
    idle_seconds: float = 3.0
    link_ttl_seconds: int = 24 * 3600
    db_path: str = "shareagent.db"
    relay_url: str = "http://127.0.0.1:8000"
    max_ws_frame_bytes: int = 256 * 1024
    replay_page_size: int = 500

    # Builds a Config, applying SHAREAGENT_* overrides to the defaults.
    @classmethod
    def from_env(cls) -> Config:
        base = cls()
        return cls(
            max_online_members=_env_int("MAX_MEMBERS", base.max_online_members),
            max_text_chars=_env_int("MAX_TEXT", base.max_text_chars),
            max_input_bytes=_env_int("MAX_INPUT", base.max_input_bytes),
            output_retention_bytes=_env_int("RETENTION", base.output_retention_bytes),
            idle_seconds=_env_float("IDLE_SECONDS", base.idle_seconds),
            link_ttl_seconds=_env_int("LINK_TTL", base.link_ttl_seconds),
            db_path=os.environ.get("SHAREAGENT_DB", base.db_path),
            relay_url=os.environ.get("SHAREAGENT_RELAY", base.relay_url),
            max_ws_frame_bytes=_env_int("MAX_FRAME", base.max_ws_frame_bytes),
            replay_page_size=_env_int("REPLAY_PAGE", base.replay_page_size),
        )
