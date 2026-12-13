"""Fail-closed Global AI Kill-Switch Guard (Firestore-backed, stateless-safe).

Enforces: ai_enabled == True AND ai_enabled_until is not None AND now_utc < ai_enabled_until.
Zero reliance on in-memory background timers across Cloud Run cold starts or autoscaling.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

from radscribe_schemas import AuditLogEntry, RuntimeFlags, UserRole

from ..store import StateStore


@dataclass(frozen=True)
class AIGateDecision:
    allowed: bool
    reason: str
    flags: RuntimeFlags
    remaining_seconds: int


class RuntimeFlagsGuard:
    """Caches Firestore runtime_flags for a short TTL (3s), immediately invalidated on writes."""

    def __init__(
        self,
        store: StateStore,
        cache_ttl_sec: float = 3.0,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self._store = store
        self._cache_ttl_sec = cache_ttl_sec
        self._clock = clock
        self._cached_flags: Optional[RuntimeFlags] = None
        self._cached_at_monotonic: float = 0.0

    def invalidate_cache(self) -> None:
        self._cached_flags = None
        self._cached_at_monotonic = 0.0

    def get_flags(self, force_refresh: bool = False) -> RuntimeFlags:
        now_mono = time.monotonic()
        if (
            not force_refresh
            and self._cached_flags is not None
            and (now_mono - self._cached_at_monotonic) < self._cache_ttl_sec
        ):
            return self._cached_flags
        flags = self._store.get_runtime_flags()
        self._cached_flags = flags
        self._cached_at_monotonic = now_mono
        return flags

    def evaluate(self, force_refresh: bool = False) -> AIGateDecision:
        """Fail-closed check: returns allowed=False unless explicitly enabled AND unexpired."""
        flags = self.get_flags(force_refresh=force_refresh)
        now_utc = self._clock()

        if not flags.ai_enabled:
            return AIGateDecision(
                allowed=False,
                reason="AI_DISABLED_STANDBY_ZERO_COST",
                flags=flags,
                remaining_seconds=0,
            )

        if flags.ai_enabled_until is None:
            return AIGateDecision(
                allowed=False,
                reason="AI_EXPIRATION_MISSING_FAIL_CLOSED",
                flags=flags,
                remaining_seconds=0,
            )

        expires_at = flags.ai_enabled_until
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        if now_utc >= expires_at:
            return AIGateDecision(
                allowed=False,
                reason="AI_AUTO_SHUTOFF_EXPIRED",
                flags=flags,
                remaining_seconds=0,
            )

        remaining = int((expires_at - now_utc).total_seconds())
        return AIGateDecision(
            allowed=True,
            reason="AI_LIVE_DEMO_ENABLED",
            flags=flags,
            remaining_seconds=max(0, remaining),
        )

    def update_flags(
        self,
        ai_enabled: bool,
        auto_shutoff_minutes: Optional[int],
        active_modality: Optional[str],
        actor_user_id: str,
        actor_roles: list[UserRole],
        cds_assist_enabled: Optional[bool] = None,
    ) -> RuntimeFlags:
        current = self.get_flags(force_refresh=True)
        now_utc = self._clock()
        shutoff_mins = auto_shutoff_minutes if auto_shutoff_minutes is not None else current.auto_shutoff_minutes
        modality = active_modality if active_modality is not None else current.active_modality
        cds_enabled = cds_assist_enabled if cds_assist_enabled is not None else current.cds_assist_enabled
        enabled_until = (now_utc + timedelta(minutes=shutoff_mins)) if ai_enabled else None

        updated = RuntimeFlags(
            ai_enabled=ai_enabled,
            ai_enabled_until=enabled_until,
            auto_shutoff_minutes=shutoff_mins,
            cds_assist_enabled=cds_enabled,
            active_modality=modality,
            updated_by=actor_user_id,
            updated_at=now_utc,
        )
        self._store.set_runtime_flags(updated)
        self.invalidate_cache()

        self._store.append_audit_log(
            AuditLogEntry(
                timestamp=now_utc,
                actor_user_id=actor_user_id,
                actor_roles=actor_roles,
                action="ai.flag_toggled",
                ai_enabled_at_event=ai_enabled,
                details={
                    "ai_enabled": ai_enabled,
                    "ai_enabled_until": enabled_until.isoformat() if enabled_until else None,
                    "auto_shutoff_minutes": shutoff_mins,
                    "cds_assist_enabled": cds_enabled,
                    "active_modality": modality,
                },
            )
        )
        return updated

    def expire_if_stale(self) -> bool:
        """Called by Cloud Scheduler (or diagnostics) to flip expired UI flag back to false."""
        decision = self.evaluate(force_refresh=True)
        if decision.flags.ai_enabled and not decision.allowed:
            self.update_flags(
                ai_enabled=False,
                auto_shutoff_minutes=decision.flags.auto_shutoff_minutes,
                active_modality=decision.flags.active_modality,
                actor_user_id="system_auto_shutoff",
                actor_roles=[UserRole.SUPER_ADMIN],
            )
            return True
        return False
