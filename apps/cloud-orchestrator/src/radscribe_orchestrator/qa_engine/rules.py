"""Deterministic Non-SaMD Transcription QA Engine.

Strictly compares human-spoken/typed text against human-drawn workstation markings.
NEVER evaluates clinical accuracy against raw diagnostic pixels.
"""

from __future__ import annotations

import re
from typing import Optional

from radscribe_schemas import (
    EstimatedSide,
    MarkingEvent,
    MarkingEventType,
    QAConfig,
    QAEventType,
    QAFlagEvent,
    QARuleType,
    QASeverity,
    StudyContext,
)

from ..math.longitudinal import to_canonical_mm

_DICTATED_NUM_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:[x×]|by)?\s*(?:(\d+(?:\.\d+)?)\s*)?(mm|millimeters?|cm|centimeters?)\b",
    re.IGNORECASE,
)
_RIGHT_RE = re.compile(r"\b(right|rul|rml|rll|right-sided)\b", re.IGNORECASE)
_LEFT_RE = re.compile(r"\b(left|lul|lll|left-sided)\b", re.IGNORECASE)


def estimate_anatomical_side(
    centroid_x: Optional[float],
    left_edge_tag: Optional[str],
    right_edge_tag: Optional[str],
    midline_margin: float = 0.08,
) -> EstimatedSide:
    """Determine anatomical side from caliper centroid relative to viewport midline + orientation tags.

    In standard axial CT, patient RIGHT is on viewer-left (left_edge='R') and
    patient LEFT is on viewer-right (right_edge='L'). Never treats HUD edge markers
    as lesion laterality on their own.
    """
    if centroid_x is None:
        return EstimatedSide.UNKNOWN
    if abs(centroid_x - 0.5) <= midline_margin:
        return EstimatedSide.MIDLINE

    left_tag = (left_edge_tag or "").strip().upper()
    right_tag = (right_edge_tag or "").strip().upper()

    # Only axial/coronal left-right views have R/L horizontal orientation tags
    if {left_tag, right_tag} != {"R", "L"}:
        return EstimatedSide.UNKNOWN

    if centroid_x < 0.5:
        return EstimatedSide.RIGHT if left_tag == "R" else EstimatedSide.LEFT
    return EstimatedSide.LEFT if right_tag == "L" else EstimatedSide.RIGHT


def _extract_dictated_mm_values(dictated_text: str) -> list[float]:
    values: list[float] = []
    for match in _DICTATED_NUM_RE.finditer(dictated_text):
        v1 = float(match.group(1))
        v2 = float(match.group(2)) if match.group(2) else None
        unit_raw = match.group(3).lower()
        unit = "cm" if unit_raw.startswith("c") else "mm"
        values.append(to_canonical_mm(v1, unit))
        if v2 is not None:
            values.append(to_canonical_mm(v2, unit))
    return values


def evaluate_transcription_qa(
    *,
    dictated_text: str,
    marking: MarkingEvent,
    qa_config: QAConfig,
    sequence_num: int = 0,
) -> list[QAFlagEvent]:
    """Run deterministic transcription QA checks between dictated text and a bound caliper."""
    flags: list[QAFlagEvent] = []

    # 1. Numeric / Unit Mismatch Check (normalizes cm <-> mm before comparing)
    if marking.measurement is not None:
        caliper_mm = marking.measurement.long_axis_mm or marking.measurement.canonical_mm
        if caliper_mm is not None:
            spoken_vals = _extract_dictated_mm_values(dictated_text)
            if spoken_vals:
                closest = min(spoken_vals, key=lambda v: abs(v - caliper_mm))
                diff_mm = abs(closest - caliper_mm)
                if diff_mm > qa_config.numeric_tolerance_mm:
                    flags.append(
                        QAFlagEvent(
                            event_type=QAEventType.RAISED,
                            session_id=marking.session_id,
                            workstation_id=marking.workstation_id,
                            sequence_num=sequence_num,
                            rule_type=QARuleType.NUMERIC_MISMATCH,
                            severity=QASeverity.WARNING,
                            marking_id=marking.marking_id,
                            message=(
                                f"Dictated measurement ({closest:.1f} mm normalized) differs from "
                                f"workstation caliper ({caliper_mm:.1f} mm) by {diff_mm:.1f} mm."
                            ),
                            dictated_text=dictated_text,
                            dictated_value_mm=closest,
                            caliper_value_mm=caliper_mm,
                            caliper_display=marking.measurement.raw_text,
                        )
                    )

    # 2. Orientation-Aware Centroid Laterality Soft Check
    if qa_config.enable_laterality_soft_check:
        has_right = bool(_RIGHT_RE.search(dictated_text))
        has_left = bool(_LEFT_RE.search(dictated_text))
        # Only check when dictated sentence unambiguously references a single side
        if has_right ^ has_left:
            spoken_side = EstimatedSide.RIGHT if has_right else EstimatedSide.LEFT
            caliper_side = marking.estimated_side
            if caliper_side == EstimatedSide.UNKNOWN and marking.centroid_normalized is not None:
                caliper_side = estimate_anatomical_side(
                    centroid_x=marking.centroid_normalized.x,
                    left_edge_tag=marking.hud.orientation_tags.left_edge,
                    right_edge_tag=marking.hud.orientation_tags.right_edge,
                )
            if caliper_side in (EstimatedSide.LEFT, EstimatedSide.RIGHT) and caliper_side != spoken_side:
                flags.append(
                    QAFlagEvent(
                        event_type=QAEventType.RAISED,
                        session_id=marking.session_id,
                        workstation_id=marking.workstation_id,
                        sequence_num=sequence_num,
                        rule_type=QARuleType.LATERALITY_SOFT_CHECK,
                        severity=QASeverity.SOFT_NOTICE,
                        marking_id=marking.marking_id,
                        message=(
                            f"Soft laterality notice: dictated '{spoken_side.value}', while caliper "
                            f"centroid sits on the '{caliper_side.value}' side of the viewport midline."
                        ),
                        dictated_text=dictated_text,
                        caliper_display=marking.measurement.raw_text if marking.measurement else None,
                    )
                )

    return flags


def check_unreferenced_calipers(
    *,
    session_id: str,
    markings: list[MarkingEvent],
    qa_config: QAConfig,
) -> list[QAFlagEvent]:
    """Pre-signoff check flagging active CURRENT calipers not yet cited in the report."""
    if not qa_config.enable_unreferenced_caliper_check:
        return []

    flags: list[QAFlagEvent] = []
    for idx, m in enumerate(markings):
        if m.event_type == MarkingEventType.DELETED:
            continue
        if m.hud.study_context == StudyContext.PRIOR:
            continue
        if not m.cited_in_report and m.measurement is not None:
            flags.append(
                QAFlagEvent(
                    event_type=QAEventType.RAISED,
                    session_id=session_id,
                    workstation_id=m.workstation_id,
                    sequence_num=idx,
                    rule_type=QARuleType.UNREFERENCED_CALIPER,
                    severity=QASeverity.WARNING,
                    marking_id=m.marking_id,
                    message=(
                        f"Uncited CURRENT caliper '{m.measurement.raw_text}' "
                        f"(Series {m.hud.series_number}, Image {m.hud.image_number}) is not referenced in the report."
                    ),
                    caliper_value_mm=m.measurement.canonical_mm,
                    caliper_display=m.measurement.raw_text,
                )
            )
    return flags
