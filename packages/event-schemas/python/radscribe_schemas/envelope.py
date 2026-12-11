"""Universal event envelope and RFC 9562 UUIDv7 generator."""

from __future__ import annotations

import os
import time
import uuid
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "2.0.0"


def generate_uuidv7() -> str:
    """Generate a time-ordered RFC 9562 UUIDv7 string (works on Python 3.11+)."""
    timestamp_ms = int(time.time() * 1000)
    rand_bytes = os.urandom(10)

    # 48-bit big-endian millisecond timestamp
    ts_bytes = timestamp_ms.to_bytes(6, byteorder="big")
    # Set version 7 (0111) in top 4 bits of byte 6
    b6 = (rand_bytes[0] & 0x0F) | 0x70
    b7 = rand_bytes[1]
    # Set RFC 4122/9562 variant (10xx) in top 2 bits of byte 8
    b8 = (rand_bytes[2] & 0x3F) | 0x80
    raw = ts_bytes + bytes([b6, b7, b8]) + rand_bytes[3:10]
    return str(uuid.UUID(bytes=raw))


def now_ms() -> int:
    """Return current UTC epoch timestamp in milliseconds."""
    return int(time.time() * 1000)


class EventEnvelope(BaseModel):
    """Universal envelope attached to all streamed RadScribe events."""

    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(default_factory=generate_uuidv7, description="Time-ordered UUIDv7 for idempotency.")
    schema_version: str = Field(default=SCHEMA_VERSION, description="Canonical schema semver.")
    event_type: str = Field(..., min_length=3, description="Namespaced event type identifier.")
    session_id: str = Field(..., min_length=1, description="Active reading session identifier.")
    workstation_id: str = Field(..., min_length=1, description="Paired workstation device identifier.")
    sequence_num: int = Field(..., ge=0, description="Monotonic per-workstation sequence number.")
    client_ts_ms: int = Field(default_factory=now_ms, ge=0, description="Client capture UTC timestamp (ms).")
    server_ts_ms: Optional[int] = Field(default=None, ge=0, description="Server receipt UTC timestamp (ms).")
