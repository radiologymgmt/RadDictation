"""Unit tests for canonical SI normalization, bidirectional delta math, and zero-guards."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "event-schemas" / "python"))
sys.path.insert(0, str(ROOT / "apps" / "cloud-orchestrator" / "src"))

from radscribe_orchestrator.math.longitudinal import compute_longitudinal_delta, parse_measurement_text  # noqa: E402
from radscribe_schemas import (  # noqa: E402
    HudMetadata,
    MarkingEvent,
    MeasurementUnit,
    MeasurementValue,
    PriorMarkingRecord,
    RadiologistPreferences,
    StudyContext,
)


def _make_current(raw_text: str, series: int = 4, image: int = 112) -> MarkingEvent:
    return MarkingEvent(
        session_id="s1",
        workstation_id="ws1",
        sequence_num=1,
        measurement=parse_measurement_text(raw_text),
        hud=HudMetadata(series_number=series, image_number=image, study_context=StudyContext.CURRENT),
    )


def _make_prior(raw_text: str, verified: bool = True, study_date: str = "2025-06-14") -> PriorMarkingRecord:
    return PriorMarkingRecord(
        study_id="prior_1",
        study_date=study_date,
        measurement=parse_measurement_text(raw_text),
        verified=verified,
        verified_by="curator_1" if verified else None,
    )


def test_mixed_cm_and_mm_longitudinal_delta() -> None:
    cur = _make_current("21.4 mm", series=5, image=214)
    pri = _make_prior("2.1 cm")  # 21.0 mm
    delta = compute_longitudinal_delta(cur, pri)
    assert delta.metric == "linear_mm"
    assert delta.current_value == 21.4
    assert delta.prior_value == 21.0
    assert delta.abs_delta == pytest.approx(0.4)
    assert delta.pct_delta == pytest.approx(1.9)
    assert "(Series 5, Image 214; previously 21.0 mm on 2025-06-14, +1.9%)" == delta.formatted_citation


def test_bidirectional_caliper_delta_and_short_citation() -> None:
    cur = _make_current("16.0 x 11.4 mm", series=3, image=88)
    pri = _make_prior("13.0 x 9.5 mm")
    prefs = RadiologistPreferences(preferred_length_unit="mm", decimal_places=1, citation_format="short")
    delta = compute_longitudinal_delta(cur, pri, prefs=prefs)
    assert delta.metric == "long_axis_mm"
    assert delta.abs_delta == pytest.approx(3.0)
    assert delta.pct_delta == pytest.approx(23.1)
    assert delta.secondary_short_axis_abs_delta == pytest.approx(1.9)
    assert delta.secondary_short_axis_pct_delta == pytest.approx(20.0)
    assert delta.formatted_citation.startswith("(Se 3, Im 88; previously 13.0 mm x 9.5 mm")


def test_zero_prior_value_does_not_divide_by_zero() -> None:
    cur = _make_current("8.5 mm")
    pri = PriorMarkingRecord(
        study_id="prior_1",
        study_date="2025-06-14",
        measurement=MeasurementValue(raw_text="0 mm", display_value=0.0, display_unit=MeasurementUnit.MM, canonical_mm=0.0),
        verified=True,
        verified_by="curator_1",
    )
    delta = compute_longitudinal_delta(cur, pri)
    assert delta.is_previously_unmeasured is True
    assert delta.pct_delta is None
    assert "new / previously unmeasured" in delta.formatted_citation


def test_unverified_prior_is_strictly_rejected() -> None:
    cur = _make_current("18.4 mm")
    unverified_pri = _make_prior("14.2 mm", verified=False)
    with pytest.raises(ValueError, match="unverified"):
        compute_longitudinal_delta(cur, unverified_pri)
