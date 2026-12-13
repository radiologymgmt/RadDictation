"""Phase 3 tests: Structured DeltaOp routing, fast commands, safety/parity gates, guidelines, profiler, HL7/FHIR, and WS /ws/dictation."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "event-schemas" / "python"))
sys.path.insert(0, str(ROOT / "apps" / "cloud-orchestrator" / "src"))

from radscribe_orchestrator.main import create_app  # noqa: E402
from radscribe_orchestrator.settings import Settings  # noqa: E402
from radscribe_orchestrator.store import InMemoryStateStore  # noqa: E402

AUTH_HEADERS = {"X-Demo-User-Id": "admin_demo"}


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


def test_ws_dictation_fast_commands_undo_macros_and_parity() -> None:
    client = _make_client()
    with client.websocket_connect("/ws/dictation") as ws:
        ws.send_json({"type": "init_session", "sessionId": "ws_test_01", "templateId": "ct_cap_default"})
        init_state = ws.receive_json()
        assert init_state["type"] == "state_sync"
        assert init_state["templateId"] == "ct_cap_default"

        # 1. Dictate an abnormal RUL pulmonary nodule
        ws.send_json(
            {
                "type": "utterance_text",
                "text": "Right upper lobe solid pulmonary nodule measures 18.4 mm.",
                "source": "text_input",
            }
        )
        s1 = ws.receive_json()
        assert "18.4 mm" in s1["fields"]["lungs_airways"]["text"]
        assert s1["fields"]["lungs_airways"]["is_abnormal"] is True
        assert s1["canUndo"] is True
        # Parity gate catches abnormal finding missing from Impression
        assert any(i["code"] == "FINDING_MISSING_FROM_IMPRESSION" for i in s1["parityIssues"])

        # 2. Fast command: "compare to prior"
        ws.send_json({"type": "utterance_text", "text": "compare to prior", "source": "text_input"})
        s_cmp = ws.receive_json()
        assert "14.2 mm" in s_cmp["fields"]["lungs_airways"]["text"]
        assert "increased" in s_cmp["fields"]["lungs_airways"]["text"].lower()

        # 3. Fast command: "macro steatosis" AND natural auto-match "simple renal cyst"
        ws.send_json({"type": "utterance_text", "text": "macro steatosis", "source": "text_input"})
        s_macro = ws.receive_json()
        assert "steatosis" in s_macro["fields"]["liver_biliary"]["text"].lower()

        ws.send_json({"type": "utterance_text", "text": "simple renal cyst", "source": "text_input"})
        s_auto = ws.receive_json()
        assert "bosniak i" in s_auto["fields"]["kidneys_ureters"]["text"].lower()
        # Undo auto-matched renal cyst so subsequent undo tests steatosis
        ws.send_json({"type": "utterance_text", "text": "scratch that", "source": "text_input"})
        _ = ws.receive_json()

        # 4. Fast command: "scratch that" undoes the macro
        ws.send_json({"type": "utterance_text", "text": "scratch that", "source": "text_input"})
        s_undo = ws.receive_json()
        assert "steatosis" not in s_undo["fields"]["liver_biliary"]["text"].lower()

        # 5. Sex/Anatomy mismatch gate (patient_sex=F + prostate mention)
        ws.send_json({"type": "utterance_text", "text": "Enlarged prostate gland.", "source": "text_input"})
        s_sex = ws.receive_json()
        assert any(i["code"] == "SEX_ANATOMY_MISMATCH" for i in s_sex["parityIssues"])

        # 6. Binary PCM frame with AI Kill-Switch OFF fails closed ($0.00 standby)
        ws.send_bytes(b"\x01\x00\x00\x00" + (b"\x00\x01" * 1600))
        ws.send_json({"type": "commit_audio", "vadMs": 450})
        err_or_sync = ws.receive_json()
        assert err_or_sync["type"] == "error"
        assert "Kill-Switch" in err_or_sync["message"]
        _ = ws.receive_json()  # state_sync follows


def test_cds_assist_guidelines_critical_comm_and_hl7_fhir_export() -> None:
    client = _make_client()

    # Enable AI + CDS Assist via admin runtime-flags
    r_flag = client.put(
        "/api/v1/runtime-flags",
        headers=AUTH_HEADERS,
        json={"ai_enabled": True, "auto_shutoff_minutes": 30, "cds_assist_enabled": True},
    )
    assert r_flag.status_code == 200
    assert r_flag.json()["flags"]["cds_assist_enabled"] is True

    with client.websocket_connect("/ws/dictation") as ws:
        ws.send_json({"type": "init_session", "sessionId": "ws_cds_01", "templateId": "ct_cap_default"})
        _ = ws.receive_json()

        # Dictate 9 mm pulmonary nodule + acute pneumothorax
        ws.send_json(
            {
                "type": "utterance_text",
                "text": "Right upper lobe 9 mm solid pulmonary nodule and large right pneumothorax.",
                "source": "text_input",
            }
        )
        s1 = ws.receive_json()
        assert any(g["guideline_name"] == "Fleischner Society 2017" for g in s1["guidelines"])
        assert any(f["code"] == "ACR_CRITICAL_FINDING" for f in s1["safetyFlags"])

        # Insert Fleischner guideline into Impression
        gid = s1["guidelines"][0]["guideline_id"]
        ws.send_json({"type": "insert_guideline", "guidelineId": gid})
        s_g = ws.receive_json()
        assert "Fleischner Society 2017" in s_g["fields"]["impression"]["text"]

        # Log closed-loop ACR Critical Finding communication
        ws.send_json(
            {
                "type": "log_critical_comm",
                "communicatedTo": "Dr. Sarah Jenkins",
                "method": "Phone",
            }
        )
        s_c = ws.receive_json()
        assert len(s_c["criticalComms"]) == 1
        assert all(f["resolved"] for f in s_c["safetyFlags"] if f["code"] == "ACR_CRITICAL_FINDING")

    # Verify deterministic HL7v2 ORU^R01 and FHIR R4 DiagnosticReport exports include the logged comm
    r_hl7 = client.post(
        "/api/v1/export/hl7",
        headers=AUTH_HEADERS,
        json={"sessionId": "ws_cds_01", "accessionNumber": "RAD-2026-99911"},
    )
    assert r_hl7.status_code == 200
    hl7 = r_hl7.json()["hl7"]
    assert "ORU^R01" in hl7
    assert "RAD-2026-99911" in hl7
    assert "Dr. Sarah Jenkins" in hl7

    r_fhir = client.post(
        "/api/v1/export/fhir",
        headers=AUTH_HEADERS,
        json={"sessionId": "ws_cds_01"},
    )
    assert r_fhir.status_code == 200
    fhir = r_fhir.json()["fhir"]
    assert fhir["resourceType"] == "DiagnosticReport"
    assert "Dr. Sarah Jenkins" in fhir["conclusion"]


def test_offline_style_profiler_dlp_and_extraction() -> None:
    client = _make_client()
    raw = (
        "Patient: John Smith\nMRN: 8821942\nDOB: 04/12/1968\nPhone: 555-321-9876\n"
        "FINDINGS:\nLungs: 14 mm right upper lobe nodule.\nIMPRESSION:\n1. 14 mm RUL nodule."
    )
    r_deid = client.post("/api/v1/profiler/deidentify", headers=AUTH_HEADERS, json={"rawText": raw})
    assert r_deid.status_code == 200
    deid = r_deid.json()
    scrubbed = deid["previews"][0]["scrubbed_text"]
    assert "John Smith" not in scrubbed
    assert "8821942" not in scrubbed
    assert "555-321-9876" not in scrubbed

    r_ext = client.post(
        "/api/v1/profiler/extract",
        headers=AUTH_HEADERS,
        json={
            "radiologistName": "Dr. Hopkins",
            "modality": "CT_CAP",
            "scrubbedReports": [scrubbed],
        },
    )
    assert r_ext.status_code == 200
    prof = r_ext.json()["profile"]
    assert prof["radiologist_name"] == "Dr. Hopkins"
    assert prof["unit_rule"] == "always_mm"
    assert prof["impression_format"] == "numbered"


def test_ny_imaging_mri_abdomen_pelvis_base_template_and_multi_clause_override() -> None:
    client = _make_client()
    with client.websocket_connect("/ws/dictation") as ws:
        ws.send_json({"type": "init_session", "sessionId": "ws_mri_01", "templateId": "mri_abdomen_pelvis"})
        init_state = ws.receive_json()
        assert init_state["type"] == "state_sync"
        assert init_state["templateId"] == "mri_abdomen_pelvis"
        # Verify exact NY Imaging normal baselines are pre-populated
        assert init_state["fields"]["liver"]["text"] == (
            "The liver is normal in morphology. Normal hepatic signal intensity. "
            "No evidence for fat or iron deposition. The parenchyma enhances homogeneously "
            "without suspicious focal lesion. The portal veins are patent. Patent hepatic veins."
        )
        assert init_state["fields"]["biliary_system"]["text"] == (
            "No intrahepatic biliary ductal dilatation. The common duct is normal in caliber."
        )
        assert init_state["fields"]["spleen"]["text"] == (
            "The spleen is normal in size. No focal suspicious splenic lesion. Patent splenic vein."
        )
        assert init_state["fields"]["kidneys"]["text"] == (
            "No hydronephrosis. Nephrograms are symmetric. No enhancing renal lesion."
        )
        assert init_state["fields"]["reproductive"]["text"] == (
            "Unremarkable pelvic reproductive organs without suspicious adnexal mass."
        )
        assert init_state["fields"]["bladder"]["text"] == "Unremarkable."

        # Multi-clause free speech should route each clause and override normal baselines
        ws.send_json(
            {
                "type": "utterance_text",
                "text": "Cholelithiasis without wall thickening. Right kidney angiomyolipoma measures 1.4 cm. Prior splenectomy.",
                "source": "speech",
            }
        )
        s1 = ws.receive_json()
        assert "Cholelithiasis" in s1["fields"]["biliary_system"]["text"]
        assert "common duct is normal" not in s1["fields"]["biliary_system"]["text"]
        assert s1["fields"]["biliary_system"]["is_abnormal"] is True

        assert "1.4 cm" in s1["fields"]["kidneys"]["text"]
        assert "No enhancing renal lesion." not in s1["fields"]["kidneys"]["text"]
        assert s1["fields"]["kidneys"]["is_abnormal"] is True

        assert "splenectomy" in s1["fields"]["spleen"]["text"].lower()
        assert "normal in size" not in s1["fields"]["spleen"]["text"].lower()
        assert s1["fields"]["spleen"]["is_abnormal"] is True

        # Unchanged organs retain exact NY Imaging baseline
        assert s1["fields"]["liver"]["text"].startswith("The liver is normal in morphology.")
        assert s1["fields"]["liver"]["is_abnormal"] is False

    # Verify deterministic ABDOMEN: and PELVIS: rendering in HL7 export
    r_hl7 = client.post(
        "/api/v1/export/hl7",
        headers=AUTH_HEADERS,
        json={"sessionId": "ws_mri_01", "accessionNumber": "MRI-2026-4410"},
    )
    assert r_hl7.status_code == 200
    hl7_body = r_hl7.json()["hl7"]
    assert "ABDOMEN:" in hl7_body
    assert "PELVIS:" in hl7_body
    assert "Cholelithiasis" in hl7_body
    assert "1.4 cm" in hl7_body


def test_non_clinical_speech_omission_create_impression_and_session_autoprovision() -> None:
    client = _make_client()

    # 1. GET /api/v1/sessions/{id} auto-provisions arbitrary worklist/demo sessions without 404
    for sid in ("demo_session_01", "session_1797187802308"):
        r_sess = client.get(f"/api/v1/sessions/{sid}", headers=AUTH_HEADERS)
        assert r_sess.status_code == 200
        assert r_sess.json()["session"]["session_id"] == sid

    with client.websocket_connect("/ws/dictation") as ws:
        ws.send_json({"type": "init_session", "sessionId": "ws_filter_01", "templateId": "mri_abdomen_pelvis"})
        init_state = ws.receive_json()
        orig_liver = init_state["fields"]["liver"]["text"]

        # 2. Random non-clinical speech must NOT populate LIVER or any other report field
        ws.send_json({"type": "utterance_text", "text": "The dog ran very fast.", "source": "text_input"})
        s_ign = ws.receive_json()
        assert s_ign["fields"]["liver"]["text"] == orig_liver
        assert all(not f["is_modified"] for f in s_ign["fields"].values())
        assert s_ign["utterances"][-1]["command_action"] == "omitted_non_clinical"

        # 3. Dictate a real clinical finding, then trigger "Create Impression" and "Accept Impression"
        ws.send_json(
            {
                "type": "utterance_text",
                "text": "Cholelithiasis without wall thickening.",
                "source": "text_input",
            }
        )
        s_find = ws.receive_json()
        assert "Cholelithiasis" in s_find["fields"]["biliary_system"]["text"]

        ws.send_json({"type": "utterance_text", "text": "Create Impression", "source": "text_input"})
        s_draft = ws.receive_json()
        assert s_draft["draftedImpression"] is not None
        assert "Cholelithiasis" in s_draft["draftedImpression"]

        ws.send_json({"type": "utterance_text", "text": "Accept Impression", "source": "text_input"})
        s_acc = ws.receive_json()
        assert s_acc["draftedImpression"] is None
        assert "Cholelithiasis" in s_acc["fields"]["impression"]["text"]


