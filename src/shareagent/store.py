# SQLite storage: sessions, credential hashes, and the append-only event log.
#
# The log is the single source of truth for replay. Each session owns a counter,
# and append bumps it and inserts the row in one transaction, so seq is strictly
# increasing and gap-free at write time. Late joiners read from any seq.
# Output events are trimmed to a byte budget, so replay may skip the seq values
# of trimmed output; clients dedupe by seq and never assume contiguity.
# Credentials are stored only as SHA-256 digests and compared in constant time.

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from shareagent.errors import BadCredentials, LinkRevoked, UnknownSession
from shareagent.protocol import EventType

Clock = Callable[[], float]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
  id TEXT PRIMARY KEY, host_hash TEXT NOT NULL, guest_hash TEXT NOT NULL,
  created_at REAL NOT NULL, expires_at REAL NOT NULL,
  revoked INTEGER NOT NULL DEFAULT 0, ended INTEGER NOT NULL DEFAULT 0,
  next_seq INTEGER NOT NULL DEFAULT 1, output_bytes INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS events (
  session_id TEXT NOT NULL, seq INTEGER NOT NULL, type TEXT NOT NULL,
  ts REAL NOT NULL, data TEXT NOT NULL, size INTEGER NOT NULL,
  PRIMARY KEY (session_id, seq));
"""


# One persisted log entry.
@dataclass(frozen=True)
class Event:
    seq: int
    type: EventType
    ts: float
    data: dict[str, Any]

    # Returns the JSON-ready frame sent to browsers.
    def to_wire(self) -> dict[str, Any]:
        return {
            "kind": "event",
            "seq": self.seq,
            "type": self.type.value,
            "ts": self.ts,
            "data": self.data,
        }


def _digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


# SQLite-backed session and event storage with an injected clock.
class Store:
    def __init__(self, path: str, retention_bytes: int, clock: Clock = time.time) -> None:
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.executescript(_SCHEMA)
        self._retention = retention_bytes
        self._clock = clock

    def close(self) -> None:
        self._db.close()

    # Creates a session; returns (session_id, host_token, guest_secret), plaintext only here.
    def create_session(self, ttl_seconds: int) -> tuple[str, str, str]:
        sid = secrets.token_hex(8)
        host, guest = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
        now = self._clock()
        self._db.execute(
            "INSERT INTO sessions (id, host_hash, guest_hash, created_at, expires_at)"
            " VALUES (?,?,?,?,?)",
            (sid, _digest(host), _digest(guest), now, now + ttl_seconds),
        )
        return sid, host, guest

    def _row(self, sid: str) -> tuple[str, str, float, int, int]:
        row = self._db.execute(
            "SELECT host_hash, guest_hash, expires_at, revoked, ended FROM sessions WHERE id=?",
            (sid,),
        ).fetchone()
        if row is None:
            raise UnknownSession("unknown session")
        return row  # type: ignore[no-any-return]

    # Raises BadCredentials unless token matches the session host token.
    def verify_host(self, sid: str, token: str) -> None:
        host_hash, _, _, _, ended = self._row(sid)
        if not hmac.compare_digest(host_hash, _digest(token)):
            raise BadCredentials("bad host token")
        if ended:
            raise LinkRevoked("session ended")

    # Raises unless the secret matches and the link is live (not revoked, expired, or ended).
    def verify_guest(self, sid: str, secret: str) -> None:
        _, guest_hash, expires_at, revoked, ended = self._row(sid)
        if not hmac.compare_digest(guest_hash, _digest(secret)):
            raise BadCredentials("bad invite")
        if revoked or ended or self._clock() >= expires_at:
            raise LinkRevoked("invite is revoked, expired, or the session ended")

    # Invalidates the invite link.
    def revoke(self, sid: str) -> None:
        self._db.execute("UPDATE sessions SET revoked=1 WHERE id=?", (sid,))

    # Marks the session ended.
    def end(self, sid: str) -> None:
        self._db.execute("UPDATE sessions SET ended=1 WHERE id=?", (sid,))

    # Appends one event and returns it with its assigned seq. seq is strictly
    # increasing per session, which lets clients replay from any point without
    # gaps. Output events also count against the retention budget; the oldest
    # output is dropped when the budget is exceeded.
    def append(self, sid: str, etype: EventType, data: dict[str, Any]) -> Event:
        payload = json.dumps(data, separators=(",", ":"))
        size = len(payload) if etype is EventType.OUTPUT else 0
        self._db.execute("BEGIN IMMEDIATE")
        try:
            row = self._db.execute("SELECT next_seq FROM sessions WHERE id=?", (sid,)).fetchone()
            if row is None:
                raise UnknownSession("unknown session")
            seq, ts = row[0], self._clock()
            self._db.execute(
                "INSERT INTO events VALUES (?,?,?,?,?,?)",
                (sid, seq, etype.value, ts, payload, size),
            )
            self._db.execute(
                "UPDATE sessions SET next_seq=next_seq+1, output_bytes=output_bytes+? WHERE id=?",
                (size, sid),
            )
            if size:
                self._trim(sid)
            self._db.execute("COMMIT")
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        return Event(seq, etype, ts, data)

    def _trim(self, sid: str) -> None:
        total = self._db.execute("SELECT output_bytes FROM sessions WHERE id=?", (sid,)).fetchone()[
            0
        ]
        while total > self._retention:
            row = self._db.execute(
                "SELECT seq, size FROM events WHERE session_id=? AND type=? AND size>0"
                " ORDER BY seq LIMIT 1",
                (sid, EventType.OUTPUT.value),
            ).fetchone()
            if row is None:
                break
            self._db.execute("DELETE FROM events WHERE session_id=? AND seq=?", (sid, row[0]))
            total -= row[1]
        self._db.execute("UPDATE sessions SET output_bytes=? WHERE id=?", (total, sid))

    # Returns up to limit events with seq greater than after, ascending.
    def events_after(self, sid: str, after: int, limit: int) -> list[Event]:
        rows = self._db.execute(
            "SELECT seq, type, ts, data FROM events WHERE session_id=? AND seq>?"
            " ORDER BY seq LIMIT ?",
            (sid, after, limit),
        ).fetchall()
        return [Event(r[0], EventType(r[1]), r[2], json.loads(r[3])) for r in rows]
