"""Round-trip validation & Non-SaMD guardrail tests for canonical Pydantic v2 schemas."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "event-schemas" / "python"))

from radscribe_schemas import (  # noqa: E402
    SCHEMA_VERSION,
    CalibrationProfile,
    DemoCasePreset,
    EstimatedSide,
    ExtractionMethod,
    GeminiPriorExtractionOutput,
    HudMetadata,
    MarkingEvent,
    MeasurementUnit,
    MeasurementValue,
    ModalityConfig,
    OrientationTags,
    PrimitiveType,
    PriorMarkingRecord,
    QuadrantId,
    ReportTemplate,
    RuntimeFlags,
    StudyContext,
)


def test_marking_event_round_trip() -> None:
    event = MarkingEvent(
        session_id="sess_001",
        workstation_id="ws_demo_01",
        sequence_num=1,
        quadrant=QuadrantId.TOP_LEFT,
        primitive_type=PrimitiveType.LINEAR_CALIPER,
        measurement=MeasurementValue(
            raw_text="18.4 mm",
            display_value=18.4,
            display_unit=MeasurementUnit.MM,
            canonical_mm=18.4,
            confidence=0.97,
        ),
        hud=HudMetadata(
            series_number=4,
            image_number=112,
            study_date="2026-12-10",
            study_context=StudyContext.CURRENT,
            orientation_tags=OrientationTags(left_edge="R", right_edge="L"),
        ),
        estimated_side=EstimatedSide.RIGHT,
        ocr_latency_ms=84.2,
    )
    serialized = event.model_dump_json()
    restored = MarkingEvent.model_validate_json(serialized)
    assert restored.schema_version == SCHEMA_VERSION
    assert restored.event_id == event.event_id
    assert restored.measurement is not None
    assert restored.measurement.canonical_mm == 18.4
    assert restored.estimated_side == EstimatedSide.RIGHT


def test_prior_marking_requires_verifier_when_verified() -> None:
    with pytest.raises(ValidationError, match="verified_by is required"):
        PriorMarkingRecord(
            study_id="prior_001",
            study_date="2025-06-14",
            measurement=MeasurementValue(raw_text="14.2 mm", canonical_mm=14.2),
            extraction_method=ExtractionMethod.GEMINI_OCR,
            verified=True,
            verified_by=None,
        )


def test_non_samd_gemini_schema_rejects_diagnostic_impressions() -> None:
    """Strictly Non-SaMD: LLM output containing diagnostic/CADx fields MUST fail validation."""
    with pytest.raises(ValidationError):
        GeminiPriorExtractionOutput.model_validate(
            {
                "extracted_markings": [],
                "diagnostic_impression": "Suspicious for primary bronchogenic carcinoma",
            }
        )

    with pytest.raises(ValidationError):
        GeminiPriorExtractionOutput.model_validate(
            {
                "extracted_markings": [
                    {
                        "primitive_type": "linear_caliper",
                        "raw_measurement_text": "14.2 mm",
                        "malignancy_score": 0.92,
                    }
                ]
            }
        )


def test_all_seed_files_validate_against_canonical_schemas() -> None:
    seeds_dir = ROOT / "seeds"
    flags = RuntimeFlags.model_validate_json((seeds_dir / "runtime_flags.json").read_text("utf-8"))
    assert flags.ai_enabled is False
    assert flags.ai_enabled_until is None

    tpl = ReportTemplate.model_validate_json((seeds_dir / "ct_cap_template.json").read_text("utf-8"))
    assert len(tpl.sections) == 10

    mods = [ModalityConfig.model_validate(m) for m in json.loads((seeds_dir / "modalities.json").read_text("utf-8"))]
    assert any(m.modality_id == "CT_CAP" for m in mods)

    cal = CalibrationProfile.model_validate_json(
        (seeds_dir / "calibration_mock_pacs_2x2.json").read_text("utf-8")
    )
    assert len(cal.viewports) == 4

    case = DemoCasePreset.model_validate_json((seeds_dir / "demo_case_ct_cap_01.json").read_text("utf-8"))
    assert len(case.prior_markings) == 3
    assert all(pm.verified for pm in case.prior_markings)
