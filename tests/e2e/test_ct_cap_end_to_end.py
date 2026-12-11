"""Step 5 End-to-End Clinical Workflow & Regulatory Verification Suite.

Exercises the complete CT CAP Case 01 workflow end-to-end across:
- Synthetic 2x2 PACS frame rendering -> workstation-agent CaptureStateMachine + HSV + 2x Lanczos OCR
- Cloud Orchestrator FastAPI API (fail-closed AI OFF Standby -> Live AI ON -> Mid-session AI shutoff)
- Verified longitudinal prior linking (linear mm + mixed cm/mm + bidirectional)
- Non-SaMD transcription QA mismatch detection & user resolution
- Immutable append-only audit trail verification
"""

from __future__ import annotations

import base64
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packages" / "event-schemas" / "python"))
sys.path.insert(0, str(ROOT / "apps" / "cloud-orchestrator" / "src"))
sys.path.insert(0, str(ROOT / "apps" / "workstation-agent" / "src"))
sys.path.insert(0, str(ROOT / "apps" / "workstation-agent" / "tests"))

from radscribe_agent.calibration.profile import load_calibration_profile  # noqa: E402
from radscribe_agent.capture.screen import ReplayCapturer  # noqa: E402
from radscribe_agent.ocr.pipeline import MarkingCapturePipeline, PixelTemplateOCREngine  # noqa: E402
from radscribe_agent.state_machine.tracker import CaptureStateMachine  # noqa: E402
from radscribe_orchestrator.dictation.provider import MockSTTProvider  # noqa: E402
from radscribe_orchestrator.main import create_app  # noqa: E402
from radscribe_orchestrator.priors.gemini_extractor import MockGeminiAdapter  # noqa: E402
from radscribe_orchestrator.store import InMemoryStateStore  # noqa: E402
from radscribe_schemas import QAResolutionAction, QARuleType  # noqa: E402
from test_agent_and_benchmark import _render_synthetic_2x2_frame  # noqa: E402


def test_ct_cap_case_01_full_e2e_standby_and_live_ai_workflow() -> None:
    store = InMemoryStateStore(load_seeds=True)
    gemini = MockGeminiAdapter()
    stt = MockSTTProvider()
    app = create_app(store=store, gemini_adapter=gemini, stt_provider=stt)
    client = TestClient(app)

    # -------------------------------------------------------------------------
    # PHASE 1: Standby Mode (AI OFF — $0.00 Cloud AI Cost)
    # -------------------------------------------------------------------------
    rf = client.get("/api/v1/runtime-flags").json()
    assert rf["effective_enabled"] is False
    assert rf["flags"]["ai_enabled"] is False

    # Confirm STT is blocked at gateway ($0.00)
    stt_off = client.post(
        "/api/v1/dictation/transcribe",
        json={"session_id": "e2e_sess", "audio_b64": base64.b64encode(b"test").decode("ascii")},
    ).json()
    assert stt_off["mode"] == "keyboard_fallback_zero_cost"
    assert stt.call_count == 0

    # Create clinical reading session for CT CAP Case 01
    sess = client.post(
        "/api/v1/sessions",
        json={"modality_id": "CT_CAP", "template_id": "ct_cap_default", "demo_case_id": "ct_cap_case_01"},
    ).json()
    session_id = sess["session_id"]

    # Run real workstation-agent capture pipeline on synthetic 2x2 CT frames
    profile = load_calibration_profile(ROOT / "seeds" / "calibration_mock_pacs_2x2.json")
    ocr = PixelTemplateOCREngine()
    pipeline = MarkingCapturePipeline(profile=profile, ocr_engine=ocr, current_study_date="2026-12-10")

    f_before = _render_synthetic_2x2_frame()
    f_rul_nodule = _render_synthetic_2x2_frame(caliper_text="18.4 mm", caliper_x_frac=0.28, series=4, image=112)
    f_hepatic_cyst = _render_synthetic_2x2_frame(caliper_text="21.4 mm", caliper_x_frac=0.30, series=5, image=214)

    capturer = ReplayCapturer(frames=[f_before, f_rul_nodule, f_before, f_hepatic_cyst])
    sm = CaptureStateMachine(
        capturer=capturer,
        profile=profile,
        pipeline=pipeline,
        session_id=session_id,
        workstation_id="ws_e2e_01",
    )

    # Capture Marking 1: RUL pulmonary nodule (18.4 mm, Se 4, Im 112)
    sm.on_pointer_down(0.15, 0.25, ts_ms=100)
    sm.on_pointer_up(ts_ms=140)
    ev_rul = sm.poll_settle(now_ts_ms=400)
    assert ev_rul is not None
    assert ev_rul.measurement is not None
    assert ev_rul.measurement.canonical_mm == 18.4
    assert ev_rul.ocr_latency_ms is not None and ev_rul.ocr_latency_ms < 150.0

    # Ingest Marking 1 into orchestrator (works seamlessly while AI is OFF)
    ing1 = client.post(f"/api/v1/sessions/{session_id}/markings", json=ev_rul.model_dump(mode="json"))
    assert ing1.status_code == 200

    # Link Marking 1 against seeded verified prior (pm_rul_nodule_2025: 14.2 mm on 2025-06-14)
    delta1 = client.post(
        "/api/v1/longitudinal/link",
        json={
            "session_id": session_id,
            "current_marking_id": ev_rul.marking_id,
            "prior_study_id": "prior_ct_cap_2025_06_14",
            "prior_marking_id": "pm_rul_nodule_2025",
        },
    ).json()
    assert delta1["abs_delta"] == 4.2
    assert delta1["pct_delta"] == 29.6
    assert "(Series 4, Image 112; previously 14.2 mm on 2025-06-14, +29.6%)" == delta1["formatted_citation"]

    # Capture Marking 2: Segment VII hepatic cyst (21.4 mm vs 2.1 cm prior -> mixed unit math)
    sm.on_pointer_down(0.16, 0.26, ts_ms=1000)
    sm.on_pointer_up(ts_ms=1040)
    ev_liver = sm.poll_settle(now_ts_ms=1300)
    assert ev_liver is not None and ev_liver.measurement is not None
    assert ev_liver.measurement.canonical_mm == 21.4

    client.post(f"/api/v1/sessions/{session_id}/markings", json=ev_liver.model_dump(mode="json"))
    delta2 = client.post(
        "/api/v1/longitudinal/link",
        json={
            "session_id": session_id,
            "current_marking_id": ev_liver.marking_id,
            "prior_study_id": "prior_ct_cap_2025_06_14",
            "prior_marking_id": "pm_hepatic_cyst_2025",
        },
    ).json()
    assert delta2["prior_value"] == 21.0  # 2.1 cm normalized to mm
    assert delta2["pct_delta"] == 1.9

    # Still $0.00 cloud AI spend across entire Standby clinical workflow!
    spend_standby = client.get("/api/v1/telemetry/spend").json()
    assert spend_standby["estimated_total_usd"] == 0.0
    assert gemini.call_count == 0
    assert stt.call_count == 0

    # -------------------------------------------------------------------------
    # PHASE 2: Live Demo Mode (AI ON) -> Voice Dictation + Non-SaMD QA + Resolution
    # -------------------------------------------------------------------------
    assert client.put("/api/v1/runtime-flags", json={"ai_enabled": True, "auto_shutoff_minutes": 30}).status_code == 200

    # Capture an uncited 3rd caliper (18.4 mm, right side) so voice binding attaches cleanly
    capturer.set_frame_index(0)
    sm.on_pointer_down(0.15, 0.25, ts_ms=2000)
    sm.on_pointer_up(ts_ms=2040)
    ev_qa = sm.poll_settle(now_ts_ms=2300)
    assert ev_qa is not None
    client.post(f"/api/v1/sessions/{session_id}/markings", json=ev_qa.model_dump(mode="json"))

    # Dictate with deliberate numeric error ("15.4 mm") AND wrong side ("left")
    spoken = "Solid left upper lobe nodule measures 15.4 mm."
    stt_live = client.post(
        "/api/v1/dictation/transcribe",
        json={"session_id": session_id, "audio_b64": base64.b64encode(spoken.encode("utf-8")).decode("ascii")},
    ).json()
    assert stt_live["mode"] == "cloud_stt_v2_live"
    assert stt_live["transcript"] == spoken

    qa_res = client.post(
        "/api/v1/dictation/bind-and-qa",
        json={"session_id": session_id, "text": spoken, "transcript_ts_ms": ev_qa.client_ts_ms + 1500},
    ).json()
    flag_rules = {f["rule_type"] for f in qa_res["qa_flags"]}
    assert QARuleType.NUMERIC_MISMATCH.value in flag_rules
    assert QARuleType.LATERALITY_SOFT_CHECK.value in flag_rules

    # Radiologist resolves numeric flag via 'Accept Caliper Value'
    num_flag = next(f for f in qa_res["qa_flags"] if f["rule_type"] == QARuleType.NUMERIC_MISMATCH.value)
    resolved = client.post(
        f"/api/v1/sessions/{session_id}/qa/{num_flag['flag_id']}/resolve",
        json={"resolution": QAResolutionAction.ACCEPT_CALIPER.value},
    ).json()
    assert resolved["resolution"] == QAResolutionAction.ACCEPT_CALIPER.value

    # -------------------------------------------------------------------------
    # PHASE 3: Mid-Session AI Kill-Switch Shutoff & Immutable Audit Verification
    # -------------------------------------------------------------------------
    assert client.put("/api/v1/runtime-flags", json={"ai_enabled": False}).status_code == 200
    stt_after_kill = client.post(
        "/api/v1/dictation/transcribe",
        json={"session_id": session_id, "audio_b64": base64.b64encode(b"after kill").decode("ascii")},
    ).json()
    assert stt_after_kill["mode"] == "keyboard_fallback_zero_cost"
    assert stt.call_count == 1  # No extra call after kill switch

    audit = client.get("/api/v1/audit-logs?limit=100").json()
    recorded_actions = {entry["action"] for entry in audit}
    assert {
        "session.created",
        "marking.created",
        "prior.linked",
        "ai.flag_toggled",
        "dictation.audio_processed",
        "dictation.bound",
        "qa.resolved",
    }.issubset(recorded_actions)
