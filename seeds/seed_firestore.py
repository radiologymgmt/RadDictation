"""Validate and idempotently seed RadScribe defaults into Firestore (emulator or GCP)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "event-schemas" / "python"))

from radscribe_schemas import (  # noqa: E402
    CalibrationProfile,
    DemoCasePreset,
    ModalityConfig,
    ReportTemplate,
    RuntimeFlags,
)

SEEDS_DIR = Path(__file__).resolve().parent


def load_and_validate_seeds() -> dict:
    runtime_flags = RuntimeFlags.model_validate_json((SEEDS_DIR / "runtime_flags.json").read_text("utf-8"))
    template = ReportTemplate.model_validate_json((SEEDS_DIR / "ct_cap_template.json").read_text("utf-8"))
    raw_modalities = json.loads((SEEDS_DIR / "modalities.json").read_text("utf-8"))
    modalities = [ModalityConfig.model_validate(item) for item in raw_modalities]
    calibration = CalibrationProfile.model_validate_json(
        (SEEDS_DIR / "calibration_mock_pacs_2x2.json").read_text("utf-8")
    )
    demo_case = DemoCasePreset.model_validate_json((SEEDS_DIR / "demo_case_ct_cap_01.json").read_text("utf-8"))
    return {
        "runtime_flags": runtime_flags,
        "templates": [template],
        "modalities": modalities,
        "calibrations": [calibration],
        "demo_cases": [demo_case],
    }


def seed_firestore() -> None:
    validated = load_and_validate_seeds()
    if os.getenv("DRY_RUN", "false").lower() == "true":
        print("DRY_RUN=true: All seed payloads validated cleanly against canonical schemas.")
        return

    from google.cloud import firestore  # type: ignore

    project_id = os.getenv("GCP_PROJECT_ID", "radscribe-demo-project")
    db = firestore.Client(project=project_id)

    db.collection("system_config").document("runtime_flags").set(
        validated["runtime_flags"].model_dump(mode="json"), merge=True
    )
    for tpl in validated["templates"]:
        db.collection("report_templates").document(tpl.template_id).set(tpl.model_dump(mode="json"))
    for mod in validated["modalities"]:
        db.collection("modalities").document(mod.modality_id).set(mod.model_dump(mode="json"))
    for cal in validated["calibrations"]:
        db.collection("calibration_profiles").document(cal.profile_id).set(cal.model_dump(mode="json"))
    for case in validated["demo_cases"]:
        db.collection("demo_cases").document(case.case_id).set(case.model_dump(mode="json"))
        for pm in case.prior_markings:
            db.collection("prior_studies").document(pm.study_id).collection("markings").document(
                pm.prior_marking_id
            ).set(pm.model_dump(mode="json"))

    print(f"Seeded Firestore project={project_id} successfully.")


if __name__ == "__main__":
    seed_firestore()
