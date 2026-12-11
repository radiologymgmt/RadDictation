"""Integration tests proving fail-closed zero-cost AI kill-switch and Non-SaMD guardrails."""

from __future__ import annotations

import base64
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "event-schemas" / "python"))
sys.path.insert(0, str(ROOT / "apps" / "cloud-orchestrator" / "src"))

from radscribe_orchestrator.config.ai_guard import RuntimeFlagsGuard  # noqa: E402
from radscribe_orchestrator.dictation.provider import MockSTTProvider  # noqa: E402
from radscribe_orchestrator.main import create_app  # noqa: E402
from radscribe_orchestrator.priors.gemini_extractor import MockGeminiAdapter  # noqa: E402
from radscribe_orchestrator.store import InMemoryStateStore  # noqa: E402
from radscribe_schemas import RuntimeFlags  # noqa: E402


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now


def test_zero_outbound_ai_calls_when_off_and_after_auto_shutoff_expiration() -> None:
    store = InMemoryStateStore(load_seeds=True)
    clock = FakeClock(datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc))
    guard = RuntimeFlagsGuard(store=store, cache_ttl_sec=3.0, clock=clock)
    gemini = MockGeminiAdapter()
    stt = MockSTTProvider()

    app = create_app(store=store, gemini_adapter=gemini, stt_provider=stt, guard=guard)
    client = TestClient(app)

    img_b64 = base64.b64encode(b"fake-png-bytes").decode("ascii")
    audio_b64 = base64.b64encode(b"RUL nodule measures 18.4 mm").decode("ascii")

    # 1. Default state: ai_enabled is False -> ZERO outbound calls
    res_img = client.post(
        "/api/v1/priors/extract/flattened-image",
        json={"study_id": "prior_test", "image_b64": img_b64},
    )
    assert res_img.status_code == 200
    assert res_img.json()["mode"] == "deterministic_standby_zero_cost"
    assert gemini.call_count == 0

    res_stt = client.post(
        "/api/v1/dictation/transcribe",
        json={"session_id": "s1", "audio_b64": audio_b64},
    )
    assert res_stt.status_code == 200
    assert res_stt.json()["mode"] == "keyboard_fallback_zero_cost"
    assert stt.call_count == 0

    # 2. Flip AI ON with 30-minute auto-shutoff -> calls succeed & AI priors remain unverified
    toggle = client.put("/api/v1/runtime-flags", json={"ai_enabled": True, "auto_shutoff_minutes": 30})
    assert toggle.status_code == 200
    assert toggle.json()["effective_enabled"] is True

    res_img_on = client.post(
        "/api/v1/priors/extract/flattened-image",
        json={"study_id": "prior_test", "image_b64": img_b64},
    )
    assert res_img_on.status_code == 200
    assert res_img_on.json()["mode"] == "vertex_gemini_structured"
    assert gemini.call_count == 1
    assert res_img_on.json()["records"][0]["verified"] is False  # Non-SaMD verification gate

    res_stt_on = client.post(
        "/api/v1/dictation/transcribe",
        json={"session_id": "s1", "audio_b64": audio_b64},
    )
    assert res_stt_on.status_code == 200
    assert res_stt_on.json()["mode"] == "cloud_stt_v2_live"
    assert stt.call_count == 1

    # 3. Advance clock past 30-minute shutoff -> fails CLOSED with ZERO new outbound calls
    clock.now = clock.now + timedelta(minutes=31)
    res_img_expired = client.post(
        "/api/v1/priors/extract/flattened-image",
        json={"study_id": "prior_test", "image_b64": img_b64},
    )
    assert res_img_expired.json()["reason"] == "AI_AUTO_SHUTOFF_EXPIRED"
    assert gemini.call_count == 1  # Still 1: zero new calls!

    res_stt_expired = client.post(
        "/api/v1/dictation/transcribe",
        json={"session_id": "s1", "audio_b64": audio_b64},
    )
    assert res_stt_expired.json()["reason"] == "AI_AUTO_SHUTOFF_EXPIRED"
    assert stt.call_count == 1  # Still 1: zero new calls!

    # 4. Also fail closed if ai_enabled=True somehow lacks ai_enabled_until
    store.set_runtime_flags(RuntimeFlags(ai_enabled=True, ai_enabled_until=None))
    guard.invalidate_cache()
    assert guard.evaluate().allowed is False
    assert guard.evaluate().reason == "AI_EXPIRATION_MISSING_FAIL_CLOSED"
