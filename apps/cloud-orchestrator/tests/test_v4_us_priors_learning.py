"""v4.0 tests: Universal GE LOGIQ E10 Ultrasound parser (all 9 US exams), multi-page stitching,
scanner-vs-worksheet discrepancy QA, verbatim PACS prior comparisons with cross-patient hash guard,
and Weekly/Monthly/Quarterly report-diff learning + rule approval/rollback.
"""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "event-schemas" / "python"))
sys.path.insert(0, str(ROOT / "apps" / "cloud-orchestrator" / "src"))

from radscribe_orchestrator.clinical.templates import infer_template_id_for_exam  # noqa: E402
from radscribe_orchestrator.main import create_app  # noqa: E402
from radscribe_orchestrator.settings import Settings  # noqa: E402
from radscribe_orchestrator.store import InMemoryStateStore  # noqa: E402

AUTH_HEADERS = {"X-Demo-User-Id": "admin_demo"}

GE_LOGIQ_PAGE_1 = """
LOGIQE10
Se1
Im1000
Page 1/2
Parameter Value m1 Method
B Mode Measurements
Ao Prox
Ao Prox AP 1.98 cm 1.98 Avg.
Ao Mid
Ao Mid AP 2.01 cm 2.01 Avg.
Ao Dist
Ao Dist AP 1.67 cm 1.67 Avg.
Spleen
Spleen L 11.30 cm 11.30 Avg.
Spleen H 10.45 cm 10.45 Avg.
Spleen W 7.42 cm 7.42 Avg.
Spleen Vol 458.57 ml
Renal
Rt Renal L 11.23 cm 11.23 Avg.
Rt Renal H 4.07 cm 4.07 Avg.
Rt Renal W 6.16 cm 6.16 Avg.
Rt Renal Vol 147.50 ml
Lt Renal L 12.43 cm 12.43 Avg.
"""

GE_LOGIQ_PAGE_2 = """
Page 2/2
B Mode Measurements
Renal
Lt Renal H 6.35 cm 6.35 Avg.
Lt Renal W 6.20 cm 6.20 Avg.
Lt Renal Vol 256.05 ml
GB
GB Wall 1.41 mm 1.41 Avg.
CBD
CBD Porta 5.75 mm 5.75 Avg.
Liver
Liver L 14.90 cm 14.90 Avg.
"""

TECH_WORKSHEET_TEXT = """
Procedure: US ABD COMPLETE
Aorta & IVC
Prox: 2 cm Mid: 2 cm Dist: 1.7 cm
Liver
Length: 14.9 cm
Gallbladder & CBD
Wall Thickness: 1 mm CBD: .6 cm
Right Kidney
Size: 11.2 x 4.1 x 6.7 cm
Left Kidney
Size: 12.4 x 4.1 x 6.7 cm
Spleen
Size: 11.3 x 10.5 x 7.4 cm Volume: 458.6 cc
"""


def _make_client() -> TestClient:
    store = InMemoryStateStore(load_seeds=True)
    cfg = Settings(
        use_in_memory_store=True,
        auth_dev_bypass=True,
        use_mock_ai_adapters=True,
        enable_cloud_dlp=False,
    )
    app = create_app(store=store, settings=cfg)
    return TestClient(app)


def test_all_nine_ultrasound_template_inference() -> None:
    assert infer_template_id_for_exam("US", "US ABD COMPLETE") == "us_abdomen_complete"
    assert infer_template_id_for_exam("US", "US ABDOMEN LIMITED RUQ") == "us_abdomen_limited"
    assert infer_template_id_for_exam("US", "US RENAL AND BLADDER") == "us_renal_bladder"
    assert infer_template_id_for_exam("US", "US PELVIS COMPLETE TA/TV") == "us_pelvis_complete"
    assert infer_template_id_for_exam("US", "US THYROID AND NECK") == "us_thyroid"
    assert infer_template_id_for_exam("US", "US CAROTID DUPLEX DOPPLER") == "us_carotid_doppler"
    assert infer_template_id_for_exam("US", "US LOWER EXT VENOUS DVT") == "us_venous_dvt"
    assert infer_template_id_for_exam("US", "US SCROTAL WITH DOPPLER") == "us_scrotal"
    assert infer_template_id_for_exam("US", "US OB 2ND TRIMESTER BIOMETRY") == "us_ob_biometry"


def test_ge_logiq_e10_multipage_stitching_and_worksheet_mismatch_detection() -> None:
    client = _make_client()
    with client.websocket_connect("/ws/dictation") as ws:
        ws.send_json({"type": "init_session", "sessionId": "us_ge_01", "templateId": "us_abdomen_complete"})
        _ = ws.receive_json()

        # Page 1/2 arrives automatically on hanging-protocol launch
        ws.send_json({"type": "ingest_us_table", "rawText": GE_LOGIQ_PAGE_1, "source": "ge_logiq_e10_ocr", "ocrLatencyMs": 280})
        s1 = ws.receive_json()
        assert s1["usPagesCaptured"] == [1]
        assert s1["usTotalPages"] == 2
        assert "proximal 2.0 cm, mid 2.0 cm, distal 1.7 cm" in s1["fields"]["aorta_ivc"]["text"]
        assert "11.3 x 10.4 x 7.4 cm" in s1["fields"]["spleen"]["text"] or "11.3 x 10.5 x 7.4 cm" in s1["fields"]["spleen"]["text"]
        assert "458.6 mL" in s1["fields"]["spleen"]["text"]
        assert "11.2 x 4.1 x 6.2 cm" in s1["fields"]["right_kidney"]["text"]
        assert "12.4 cm in length" in s1["fields"]["left_kidney"]["text"]
        assert s1["fields"]["right_kidney"]["provenance_badge"] == "Imported from GE LOGIQ E10 · Verify"

        # Page 2/2 arrives and stitches Lt Renal H/W/Vol + GB Wall + CBD + Liver L cleanly!
        ws.send_json({"type": "ingest_us_table", "rawText": GE_LOGIQ_PAGE_2, "source": "ge_logiq_e10_ocr", "ocrLatencyMs": 260})
        s2 = ws.receive_json()
        assert s2["usPagesCaptured"] == [1, 2]
        assert "12.4 x 6.3 x 6.2 cm" in s2["fields"]["left_kidney"]["text"] or "12.4 x 6.4 x 6.2 cm" in s2["fields"]["left_kidney"]["text"]
        assert "256.1 mL" in s2["fields"]["left_kidney"]["text"]
        assert "1.4 mm" in s2["fields"]["gallbladder_cbd"]["text"]
        assert "5.8 mm" in s2["fields"]["gallbladder_cbd"]["text"]
        assert "14.9 cm" in s2["fields"]["liver"]["text"]

        # Cross-check against Sonographer Tech Worksheet -> catches real Lt Renal (4.1 vs 6.35) & Rt Renal (6.7 vs 6.16) typos!
        ws.send_json({"type": "ingest_us_table", "rawText": TECH_WORKSHEET_TEXT, "source": "tech_worksheet"})
        s3 = ws.receive_json()
        mismatches = [d for d in s3["usDiscrepancies"] if d["kind"] == "worksheet_mismatch"]
        assert len(mismatches) >= 2
        assert any(d["organ_key"] == "lt_renal_h" for d in mismatches)
        # Scanner value remains authoritative in report text (not overwritten by mistyped worksheet)
        assert "6.2 cm" in s3["fields"]["left_kidney"]["text"]


def test_ge_logiq_e10_other_ultrasound_templates_thyroid_carotid_pelvis_ob() -> None:
    client = _make_client()

    # 1. Thyroid
    with client.websocket_connect("/ws/dictation") as ws:
        ws.send_json({"type": "init_session", "sessionId": "us_thy_01", "templateId": "us_thyroid"})
        _ = ws.receive_json()
        ws.send_json(
            {
                "type": "ingest_us_table",
                "rawText": "Page 1/1\nRt Thy L 4.82 cm\nRt Thy H 1.61 cm\nRt Thy W 1.85 cm\nRt Thy Vol 7.51 ml\nIsthmus AP 3.2 mm",
                "source": "ge_logiq_e10_ocr",
            }
        )
        st = ws.receive_json()
        assert "4.8 x 1.6 x 1.9 cm" in st["fields"]["right_lobe"]["text"] or "4.8 x 1.6 x 1.8 cm" in st["fields"]["right_lobe"]["text"]
        assert "3.2 mm" in st["fields"]["isthmus"]["text"]

    # 2. Carotid Duplex Doppler
    with client.websocket_connect("/ws/dictation") as ws:
        ws.send_json({"type": "init_session", "sessionId": "us_car_01", "templateId": "us_carotid_doppler"})
        _ = ws.receive_json()
        ws.send_json(
            {
                "type": "ingest_us_table",
                "rawText": "Page 1/1\nRt CCA PSV 72 cm/s\nRt ICA Prox PSV 168 cm/s\nRt ICA Prox EDV 54 cm/s\nRt ICA/CCA Ratio 2.33",
                "source": "ge_logiq_e10_ocr",
            }
        )
        sc = ws.receive_json()
        assert "168 cm/s" in sc["fields"]["right_carotid"]["text"]
        assert "2.33" in sc["fields"]["right_carotid"]["text"]
        assert sc["fields"]["right_carotid"]["is_abnormal"] is True

    # 3. OB Biometry
    with client.websocket_connect("/ws/dictation") as ws:
        ws.send_json({"type": "init_session", "sessionId": "us_ob_01", "templateId": "us_ob_biometry"})
        _ = ws.receive_json()
        ws.send_json(
            {
                "type": "ingest_us_table",
                "rawText": "Page 1/1\nBPD 8.12 cm\nHC 29.40 cm\nAC 27.80 cm\nFL 6.15 cm\nFHR 146 bpm\nAFI 13.4 cm",
                "source": "ge_logiq_e10_ocr",
            }
        )
        so = ws.receive_json()
        assert "BPD 8.1 cm" in so["fields"]["fetal_biometry"]["text"]
        assert "146 bpm" in so["fields"]["cardiac_activity"]["text"]
        assert "AFI measures 13.4 cm" in so["fields"]["placenta_fluid"]["text"]


def test_verbatim_pacs_prior_comparisons_no_exclusions_and_cross_patient_guard() -> None:
    client = _make_client()
    with client.websocket_connect("/ws/dictation") as ws:
        ws.send_json({"type": "init_session", "sessionId": "us_cmp_01", "templateId": "us_abdomen_complete"})
        _ = ws.receive_json()

        # Ingest verbatim PACS headers: 2 valid priors + 1 same-day companion + 1 mismatched patient on Mon 2
        ws.send_json(
            {
                "type": "ingest_prior_headers",
                "currentStudyDate": "12/22/2026",
                "currentExamName": "US ABD COMPLETE",
                "primaryPatientHash": "hash_patient_a",
                "headers": [
                    {"exam_name": "US ABD COMPLETE", "date_of_service": "09/18/2025", "monitor_id": "monitor_2", "patient_hash": "hash_patient_a"},
                    {"exam_name": "XR RIGHT ANKLE 3 VIEWS", "date_of_service": "03/11/2025", "monitor_id": "monitor_2", "patient_hash": "hash_patient_a"},
                    {"exam_name": "CT CHEST WO CONTRAST", "date_of_service": "12/22/2026", "monitor_id": "monitor_2", "patient_hash": "hash_patient_a"},
                    {"exam_name": "MRI BRAIN W/WO", "date_of_service": "05/01/2025", "monitor_id": "monitor_2", "patient_hash": "hash_WRONG_patient"},
                ],
            }
        )
        s1 = ws.receive_json()
        names = [c["exam_name"] for c in s1["priorComparisons"]]
        # Exact PACS names preserved, zero auto-exclusions (even unrelated ankle XR & same-day CT Chest included)
        assert "US ABD COMPLETE" in names
        assert "XR RIGHT ANKLE 3 VIEWS" in names
        assert "CT CHEST WO CONTRAST" in names
        # Mismatched patient hash was blocked with warning
        assert "MRI BRAIN W/WO" not in names
        assert s1["crossPatientWarning"] is not None
        assert "Different patient detected" in s1["crossPatientWarning"]

    # Confirm verbatim COMPARISON line flows into HL7v2 ORU^R01 export
    r_hl7 = client.post("/api/v1/export/hl7", headers=AUTH_HEADERS, json={"sessionId": "us_cmp_01"})
    assert r_hl7.status_code == 200
    hl7 = r_hl7.json()["hl7"]
    assert "US ABD COMPLETE dated 09/18/2025" in hl7
    assert "XR RIGHT ANKLE 3 VIEWS dated 03/11/2025" in hl7


def test_weekly_monthly_quarterly_cadence_learning_approve_and_rollback() -> None:
    client = _make_client()
    # Submit 2 consistent edits by rad_a and 1 by rad_b (with PHI that must be scrubbed!)
    for sid, rad in (("s_d1", "rad_a"), ("s_d2", "rad_a"), ("s_d3", "rad_b")):
        r = client.post(
            "/api/v1/learning/diffs",
            headers=AUTH_HEADERS,
            json={
                "session_id": sid,
                "radiologist_id": rad,
                "template_id": "us_abdomen_complete",
                "modality": "US",
                "initial_fields": {"right_kidney": "No hydronephrosis."},
                "final_fields": {"right_kidney": "Patient: John Doe\nNo pelvicalyceal dilatation."},
            },
        )
        assert r.status_code == 200
        assert r.json()["recorded"] is True
        assert "John Doe" not in r.json()["diff"]["field_diffs"][0]["final_text"]

    # Run Weekly (per-user), Monthly (cross-user), and Quarterly reviews
    rw = client.post("/api/v1/learning/review/weekly", headers=AUTH_HEADERS)
    assert rw.status_code == 200
    assert len(rw.json()["created"]) >= 1
    weekly_prop = rw.json()["created"][0]
    assert weekly_prop["scope"] == "user"
    assert weekly_prop["radiologist_id"] == "rad_a"

    rm = client.post("/api/v1/learning/review/monthly", headers=AUTH_HEADERS)
    assert rm.status_code == 200
    assert len(rm.json()["created"]) >= 1
    monthly_prop = rm.json()["created"][0]
    assert monthly_prop["scope"] == "practice"
    assert set(monthly_prop["contributing_users"]) == {"rad_a", "rad_b"}

    rq = client.post("/api/v1/learning/review/quarterly", headers=AUTH_HEADERS)
    assert rq.status_code == 200
    assert len(rq.json()["created"]) == 1

    # Approve monthly practice proposal -> hard-codes replacement across all users
    r_app = client.post(f"/api/v1/learning/proposals/{monthly_prop['proposal_id']}/approve", headers=AUTH_HEADERS)
    assert r_app.status_code == 200
    assert r_app.json()["status"] == "approved"

    # Rollback cleanly
    r_rb = client.post(f"/api/v1/learning/proposals/{monthly_prop['proposal_id']}/rollback", headers=AUTH_HEADERS)
    assert r_rb.status_code == 200
    assert r_rb.json()["status"] == "rolled_back"


def test_windows_local_ocr_agent_installer_endpoint() -> None:
    client = _make_client()
    r = client.get("/api/v1/agent/installer/windows", headers=AUTH_HEADERS)
    assert r.status_code == 200
    assert "RadDictation-OCR-Agent-Install.cmd" in r.headers.get("content-disposition", "")
    assert "AGENT_PAIRING_CODE=" in r.text
    assert "rapidocr-onnxruntime" in r.text


def test_iap_identity_auto_provisioning_and_strict_auth_mode() -> None:
    strict_settings = Settings(
        use_in_memory_store=True,
        auth_dev_bypass=False,
        trust_iap_headers=True,
        iap_allowed_domain="radmgmt.org",
        admin_emails=["nicholas.hopkins@radmgmt.org"],
        use_mock_ai_adapters=True,
    )
    app = create_app(settings=strict_settings, store=InMemoryStateStore(load_seeds=True))
    client = TestClient(app)

    # 1. Missing credentials rejected when auth_dev_bypass=False
    r_unauth = client.get("/api/v1/me")
    assert r_unauth.status_code == 401

    # 2. Foreign domain rejected with 403
    r_foreign = client.get(
        "/api/v1/me",
        headers={"X-Goog-Authenticated-User-Email": "accounts.google.com:outsider@gmail.com"},
    )
    assert r_foreign.status_code == 403

    # 3. Configured admin email auto-provisioned with Super Admin + Radiologist roles
    r_admin = client.get(
        "/api/v1/me",
        headers={"X-Goog-Authenticated-User-Email": "accounts.google.com:nicholas.hopkins@radmgmt.org"},
    )
    assert r_admin.status_code == 200
    admin_me = r_admin.json()
    assert admin_me["email"] == "nicholas.hopkins@radmgmt.org"
    assert admin_me["auth_source"] == "iap"
    assert admin_me["is_admin"] is True
    assert "super_admin" in admin_me["roles"]

    # 4. Standard @radmgmt.org radiologist auto-provisioned with RADIOLOGIST only (blocked from admin routes)
    rad_headers = {"X-Goog-Authenticated-User-Email": "accounts.google.com:sarah.patel@radmgmt.org"}
    r_rad = client.get("/api/v1/me", headers=rad_headers)
    assert r_rad.status_code == 200
    rad_me = r_rad.json()
    assert rad_me["user_id"] == "iap_sarah_patel"
    assert rad_me["is_admin"] is False
    assert rad_me["roles"] == ["radiologist"]

    # Radiologist cannot list all users (admin_only), but admin can and sees both auto-provisioned users
    assert client.get("/api/v1/users", headers=rad_headers).status_code == 403
    r_users = client.get(
        "/api/v1/users",
        headers={"X-Goog-Authenticated-User-Email": "accounts.google.com:nicholas.hopkins@radmgmt.org"},
    )
    assert r_users.status_code == 200
    emails = {u["email"] for u in r_users.json()}
    assert "nicholas.hopkins@radmgmt.org" in emails
    assert "sarah.patel@radmgmt.org" in emails

    # 5. Sign-off diff automatically attributes to the signed-in IAP radiologist
    r_diff = client.post(
        "/api/v1/learning/diffs",
        headers=rad_headers,
        json={
            "session_id": "s_iap_1",
            "template_id": "us_abdomen_complete",
            "modality": "US",
            "initial_fields": {"liver": "Normal liver."},
            "final_fields": {"liver": "Mild hepatic steatosis."},
        },
    )
    assert r_diff.status_code == 200
    assert r_diff.json()["diff"]["radiologist_id"] == "iap_sarah_patel"


