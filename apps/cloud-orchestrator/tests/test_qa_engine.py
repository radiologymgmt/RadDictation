"""Unit tests for orientation-aware laterality, unit-normalized numeric QA, and unreferenced calipers."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "event-schemas" / "python"))
sys.path.insert(0, str(ROOT / "apps" / "cloud-orchestrator" / "src"))

from radscribe_orchestrator.math.longitudinal import parse_measurement_text  # noqa: E402
from radscribe_orchestrator.qa_engine.rules import (  # noqa: E402
    check_unreferenced_calipers,
    estimate_anatomical_side,
    evaluate_transcription_qa,
)
from radscribe_schemas import (  # noqa: E402
    EstimatedSide,
    HudMetadata,
    MarkingEvent,
    NormalizedPoint,
    OrientationTags,
    QAConfig,
    QARuleType,
    QASeverity,
    StudyContext,
)


def test_axial_orientation_centroid_maps_viewer_left_to_patient_right() -> None:
    # Axial CT: left_edge='R' (viewer-left is patient right), right_edge='L'
    assert estimate_anatomical_side(0.28, "R", "L") == EstimatedSide.RIGHT
    assert estimate_anatomical_side(0.74, "R", "L") == EstimatedSide.LEFT
    assert estimate_anatomical_side(0.51, "R", "L") == EstimatedSide.MIDLINE
    # Sagittal view (A/P edges) must NOT guess left/right
    assert estimate_anatomical_side(0.25, "A", "P") == EstimatedSide.UNKNOWN


def test_numeric_mismatch_and_cm_mm_equivalence() -> None:
    marking = MarkingEvent(
        session_id="s1",
        workstation_id="ws1",
        sequence_num=1,
        measurement=parse_measurement_text("18.4 mm"),
        hud=HudMetadata(
            series_number=4,
            image_number=112,
            study_context=StudyContext.CURRENT,
            orientation_tags=OrientationTags(left_edge="R", right_edge="L"),
        ),
        centroid_normalized=NormalizedPoint(x=0.30, y=0.42),
    )
    cfg = QAConfig(numeric_tolerance_mm=0.5)

    # 1.8 cm == 18.0 mm -> within 0.5 mm of 18.4 mm, right side matches viewer-left (R)
    clean_flags = evaluate_transcription_qa(
        dictated_text="Solid right upper lobe pulmonary nodule measures 1.8 cm.",
        marking=marking,
        qa_config=cfg,
    )
    assert clean_flags == []

    # Dictated wrong number (15.4 mm) AND wrong side ("left") -> both warning + soft notice
    mismatch_flags = evaluate_transcription_qa(
        dictated_text="Solid left upper lobe pulmonary nodule measures 15.4 mm.",
        marking=marking,
        qa_config=cfg,
    )
    rule_types = {f.rule_type for f in mismatch_flags}
    assert QARuleType.NUMERIC_MISMATCH in rule_types
    assert QARuleType.LATERALITY_SOFT_CHECK in rule_types
    lat_flag = next(f for f in mismatch_flags if f.rule_type == QARuleType.LATERALITY_SOFT_CHECK)
    assert lat_flag.severity == QASeverity.SOFT_NOTICE


def test_unreferenced_caliper_pre_signoff_check() -> None:
    uncited_current = MarkingEvent(
        session_id="s1",
        workstation_id="ws1",
        sequence_num=1,
        measurement=parse_measurement_text("18.4 mm"),
        hud=HudMetadata(series_number=4, image_number=112, study_context=StudyContext.CURRENT),
        cited_in_report=False,
    )
    prior_caliper = MarkingEvent(
        session_id="s1",
        workstation_id="ws1",
        sequence_num=2,
        measurement=parse_measurement_text("14.2 mm"),
        hud=HudMetadata(series_number=4, image_number=108, study_context=StudyContext.PRIOR),
        cited_in_report=False,
    )
    flags = check_unreferenced_calipers(
        session_id="s1",
        markings=[uncited_current, prior_caliper],
        qa_config=QAConfig(),
    )
    assert len(flags) == 1
    assert flags[0].marking_id == uncited_current.marking_id
