"""End-to-end API integration tests: pairing lifecycle, DICOM SR parsing, bidirectional binding, prior linking."""

from __future__ import annotations

import base64
import io
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from pydicom.dataset import Dataset, FileDataset, FileMetaDataset
from pydicom.sequence import Sequence
from pydicom.uid import ExplicitVRLittleEndian, generate_uid

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "event-schemas" / "python"))
sys.path.insert(0, str(ROOT / "apps" / "cloud-orchestrator" / "src"))

from radscribe_orchestrator.main import create_app  # noqa: E402
from radscribe_orchestrator.store import InMemoryStateStore  # noqa: E402


def _build_synthetic_dicom_sr_bytes() -> bytes:
    file_meta = FileMetaDataset()
    file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    file_meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.88.22"
    file_meta.MediaStorageSOPInstanceUID = generate_uid()

    ds = FileDataset("sr_test.dcm", {}, file_meta=file_meta, preamble=b"\0" * 128)
    ds.SOPClassUID = file_meta.MediaStorageSOPClassUID
    ds.SOPInstanceUID = file_meta.MediaStorageSOPInstanceUID
    ds.StudyDate = "20250614"
    ds.SeriesNumber = 4
    ds.InstanceNumber = 108

    unit_item = Dataset()
    unit_item.CodeValue = "mm"
    mv_item = Dataset()
    mv_item.NumericValue = "14.2"
    mv_item.MeasurementUnitsCodeSequence = Sequence([unit_item])

    cn_item = Dataset()
    cn_item.CodeMeaning = "RUL Nodule Diameter"

    num_node = Dataset()
    num_node.ValueType = "NUM"
    num_node.ConceptNameCodeSequence = Sequence([cn_item])
    num_node.MeasuredValueSequence = Sequence([mv_item])

    ds.ContentSequence = Sequence([num_node])
    buf = io.BytesIO()
    ds.save_as(buf, write_like_original=False)
    return buf.getvalue()


def test_pairing_token_single_use_and_device_revocation() -> None:
    store = InMemoryStateStore(load_seeds=True)
    app = create_app(store=store)
    client = TestClient(app)

    issue = client.post("/api/v1/pairing/tokens", json={"workstation_label": "Reading Room 2B"})
    assert issue.status_code == 200
    code = issue.json()["code"]

    exchanged = client.post("/api/v1/pairing/exchange", json={"code": code})
    assert exchanged.status_code == 200
    dev_token = exchanged.json()["device_token"]
    wid = exchanged.json()["workstation_id"]

    # Single-use: second exchange fails with 409
    assert client.post("/api/v1/pairing/exchange", json={"code": code}).status_code == 409

    # Device token authenticates session creation
    sess_res = client.post(
        "/api/v1/sessions",
        json={"modality_id": "CT_CAP"},
        headers={"X-Device-Token": dev_token},
    )
    assert sess_res.status_code == 200

    # Revoke device -> token immediately rejected
    rev = client.post(f"/api/v1/pairing/devices/{wid}/revoke")
    assert rev.status_code == 200
    assert (
        client.post(
            "/api/v1/sessions",
            json={"modality_id": "CT_CAP"},
            headers={"X-Device-Token": dev_token},
        ).status_code
        == 401
    )


def test_dicom_sr_ingestion_verification_gate_and_bidirectional_binding() -> None:
    store = InMemoryStateStore(load_seeds=True)
    app = create_app(store=store)
    client = TestClient(app)

    # 1. Deterministic DICOM SR ingestion ($0 AI cost)
    sr_b64 = base64.b64encode(_build_synthetic_dicom_sr_bytes()).decode("ascii")
    ingest = client.post(
        "/api/v1/priors/ingest/dicom",
        json={"study_id": "prior_sr_study", "dicom_b64": sr_b64},
    )
    assert ingest.status_code == 200
    assert ingest.json()["mode"] == "deterministic_dicom_zero_cost"
    pm_id = ingest.json()["records"][0]["prior_marking_id"]
    assert ingest.json()["records"][0]["measurement"]["canonical_mm"] == 14.2

    # 2. Create session and ingest two CURRENT calipers within 2 seconds (tests multi-caliper disambiguation)
    session_id = client.post("/api/v1/sessions", json={"modality_id": "CT_CAP"}).json()["session_id"]
    base_ts = 1_765_440_000_000
    m1 = client.post(
        f"/api/v1/sessions/{session_id}/markings",
        json={
            "session_id": session_id,
            "workstation_id": "ws1",
            "sequence_num": 1,
            "client_ts_ms": base_ts,
            "measurement": {"raw_text": "18.4 mm", "display_value": 18.4, "display_unit": "mm", "canonical_mm": 18.4},
            "hud": {"series_number": 4, "image_number": 112, "study_context": "CURRENT"},
        },
    ).json()["marking"]
    m2 = client.post(
        f"/api/v1/sessions/{session_id}/markings",
        json={
            "session_id": session_id,
            "workstation_id": "ws1",
            "sequence_num": 2,
            "client_ts_ms": base_ts + 2000,
            "measurement": {"raw_text": "21.4 mm", "display_value": 21.4, "display_unit": "mm", "canonical_mm": 21.4},
            "hud": {"series_number": 5, "image_number": 214, "study_context": "CURRENT"},
        },
    ).json()["marking"]

    # 3. Dictate sentence matching both calipers -> returns explicit disambiguation instead of guessing
    bind_res = client.post(
        "/api/v1/dictation/bind-and-qa",
        json={"session_id": session_id, "text": "Nodule measures 18.4 mm.", "transcript_ts_ms": base_ts + 3000},
    ).json()
    assert bind_res["transcript_event"]["requires_disambiguation"] is True
    assert set(bind_res["transcript_event"]["candidate_marking_ids"]) == {m1["marking_id"], m2["marking_id"]}

    # 4. Linking unverified prior fails with 422; verifying unlocks longitudinal delta
    link_unverified = client.post(
        "/api/v1/longitudinal/link",
        json={
            "session_id": session_id,
            "current_marking_id": m1["marking_id"],
            "prior_study_id": "prior_sr_study",
            "prior_marking_id": pm_id,
        },
    )
    assert link_unverified.status_code == 422

    verify_res = client.post(
        f"/api/v1/priors/prior_sr_study/{pm_id}/verify",
        json={"anatomy_section": "lungs_airways"},
    )
    assert verify_res.status_code == 200
    assert verify_res.json()["verified"] is True

    link_ok = client.post(
        "/api/v1/longitudinal/link",
        json={
            "session_id": session_id,
            "current_marking_id": m1["marking_id"],
            "prior_study_id": "prior_sr_study",
            "prior_marking_id": pm_id,
        },
    )
    assert link_ok.status_code == 200
    assert link_ok.json()["pct_delta"] == 29.6
    assert "+29.6%" in link_ok.json()["formatted_citation"]

    # 5. Audit log captured provenance trail
    logs = client.get("/api/v1/audit-logs").json()
    actions = {e["action"] for e in logs}
    assert {"prior.dicom_ingested", "prior.verified", "prior.linked"}.issubset(actions)


def test_help_suggestions_submission_and_audit() -> None:
    store = InMemoryStateStore(load_seeds=True)
    app = create_app(store=store)
    client = TestClient(app)

    created = client.post(
        "/api/v1/suggestions",
        json={
            "category": "templates",
            "title": "Add CTA Chest PE structured template",
            "description": "Include pulmonary arterial trunk caliber and RV/LV ratio placeholders.",
            "page_context": "/help",
        },
    )
    assert created.status_code == 200
    body = created.json()
    assert body["status"] == "submitted"
    assert body["category"] == "templates"

    listed = client.get("/api/v1/suggestions").json()
    assert len(listed) == 1
    assert listed[0]["suggestion_id"] == body["suggestion_id"]

    logs = client.get("/api/v1/audit-logs").json()
    assert any(e["action"] == "suggestion.submitted" for e in logs)
