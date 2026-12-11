"""Canonical SI unit normalization and deterministic longitudinal delta math.

Handles:
- Mixed unit normalization (cm <-> mm, cm2 <-> mm2, HU)
- Bidirectional measurements (long axis + short axis + mean diameter)
- ROI stats (area_mm2, mean_hu)
- Zero-guard protection (prior_value == 0 -> no ZeroDivisionError)
- Per-radiologist rounding and citation syntax
"""

from __future__ import annotations

import re
from typing import Optional

from radscribe_schemas import (
    LongitudinalDelta,
    MarkingEvent,
    MeasurementUnit,
    MeasurementValue,
    PriorMarkingRecord,
    RadiologistPreferences,
)

_BIDIR_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*(mm|cm)\b",
    re.IGNORECASE,
)
_LINEAR_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(mm2|cm2|mm|cm|HU)\b", re.IGNORECASE)
_HU_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*HU\b", re.IGNORECASE)


def to_canonical_mm(value: float, unit: MeasurementUnit | str) -> float:
    u = unit.value if isinstance(unit, MeasurementUnit) else unit.lower()
    if u == "cm":
        return round(value * 10.0, 4)
    if u == "mm":
        return round(value, 4)
    raise ValueError(f"Cannot convert unit '{unit}' to canonical mm")


def to_canonical_mm2(value: float, unit: MeasurementUnit | str) -> float:
    u = unit.value if isinstance(unit, MeasurementUnit) else unit.lower()
    if u == "cm2":
        return round(value * 100.0, 4)
    if u == "mm2":
        return round(value, 4)
    raise ValueError(f"Cannot convert unit '{unit}' to canonical mm2")


def parse_measurement_text(raw_text: str, confidence: float = 1.0) -> MeasurementValue:
    """Deterministically parse OCR/text measurements into canonical SI units."""
    text = raw_text.strip()
    hu_match = _HU_RE.search(text)
    mean_hu = float(hu_match.group(1)) if hu_match else None

    bidir = _BIDIR_RE.search(text)
    if bidir:
        v1, v2, unit_raw = float(bidir.group(1)), float(bidir.group(2)), bidir.group(3).lower()
        unit = MeasurementUnit.CM if unit_raw == "cm" else MeasurementUnit.MM
        mm1 = to_canonical_mm(v1, unit)
        mm2 = to_canonical_mm(v2, unit)
        long_mm, short_mm = (mm1, mm2) if mm1 >= mm2 else (mm2, mm1)
        return MeasurementValue(
            raw_text=text,
            display_value=max(v1, v2),
            display_unit=unit,
            canonical_mm=long_mm,
            long_axis_mm=long_mm,
            short_axis_mm=short_mm,
            mean_diameter_mm=round((long_mm + short_mm) / 2.0, 4),
            mean_hu=mean_hu,
            confidence=confidence,
        )

    linear = _LINEAR_RE.search(text)
    if linear:
        val, unit_raw = float(linear.group(1)), linear.group(2)
        u_low = unit_raw.lower()
        if u_low == "mm":
            return MeasurementValue(
                raw_text=text,
                display_value=val,
                display_unit=MeasurementUnit.MM,
                canonical_mm=round(val, 4),
                mean_hu=mean_hu,
                confidence=confidence,
            )
        if u_low == "cm":
            return MeasurementValue(
                raw_text=text,
                display_value=val,
                display_unit=MeasurementUnit.CM,
                canonical_mm=to_canonical_mm(val, MeasurementUnit.CM),
                mean_hu=mean_hu,
                confidence=confidence,
            )
        if u_low in ("mm2", "cm2"):
            unit = MeasurementUnit.CM2 if u_low == "cm2" else MeasurementUnit.MM2
            return MeasurementValue(
                raw_text=text,
                display_value=val,
                display_unit=unit,
                area_mm2=to_canonical_mm2(val, unit),
                mean_hu=mean_hu,
                confidence=confidence,
            )
        if u_low == "hu":
            return MeasurementValue(
                raw_text=text,
                display_value=val,
                display_unit=MeasurementUnit.HU,
                mean_hu=val,
                confidence=confidence,
            )

    return MeasurementValue(raw_text=text, mean_hu=mean_hu, confidence=confidence)


def format_length_mm(value_mm: float, prefs: RadiologistPreferences) -> str:
    if prefs.preferred_length_unit == "cm":
        cm = value_mm / 10.0
        return f"{cm:.{prefs.decimal_places}f} cm"
    return f"{value_mm:.{prefs.decimal_places}f} mm"


def format_series_image(
    series_number: Optional[int],
    image_number: Optional[int],
    prefs: RadiologistPreferences,
) -> str:
    if series_number is None and image_number is None:
        return ""
    se = str(series_number) if series_number is not None else "?"
    im = str(image_number) if image_number is not None else "?"
    if prefs.citation_format == "short":
        return f"Se {se}, Im {im}"
    return f"Series {se}, Image {im}"


def compute_longitudinal_delta(
    current: MarkingEvent,
    prior: PriorMarkingRecord,
    prefs: Optional[RadiologistPreferences] = None,
) -> LongitudinalDelta:
    """Compute exact, unit-normalized longitudinal comparison.

    Strictly refuses unverified prior markings (Non-SaMD human verification gate).
    """
    if not prior.verified:
        raise ValueError(
            f"Prior marking '{prior.prior_marking_id}' is unverified and cannot be linked into an active report."
        )
    if current.measurement is None:
        raise ValueError("Current marking has no numeric measurement to compare.")

    prefs = prefs or RadiologistPreferences()
    cur_m = current.measurement
    pri_m = prior.measurement

    # Normalize canonical mm if only display_value/display_unit were set
    cur_mm = cur_m.long_axis_mm or cur_m.canonical_mm
    if cur_mm is None and cur_m.display_value is not None and cur_m.display_unit in (
        MeasurementUnit.MM,
        MeasurementUnit.CM,
    ):
        cur_mm = to_canonical_mm(cur_m.display_value, cur_m.display_unit)

    pri_mm = pri_m.long_axis_mm or pri_m.canonical_mm
    if pri_mm is None and pri_m.display_value is not None and pri_m.display_unit in (
        MeasurementUnit.MM,
        MeasurementUnit.CM,
    ):
        pri_mm = to_canonical_mm(pri_m.display_value, pri_m.display_unit)

    se_im = format_series_image(current.hud.series_number, current.hud.image_number, prefs)
    prefix = f"{se_im}; " if se_im else ""

    # 1. Bidirectional pair comparison (long axis + short axis)
    if (
        cur_m.long_axis_mm is not None
        and cur_m.short_axis_mm is not None
        and pri_m.long_axis_mm is not None
        and pri_m.short_axis_mm is not None
    ):
        long_abs = round(cur_m.long_axis_mm - pri_m.long_axis_mm, 3)
        long_pct = round((long_abs / pri_m.long_axis_mm) * 100.0, 1) if pri_m.long_axis_mm != 0 else None
        short_abs = round(cur_m.short_axis_mm - pri_m.short_axis_mm, 3)
        short_pct = round((short_abs / pri_m.short_axis_mm) * 100.0, 1) if pri_m.short_axis_mm != 0 else None

        pri_disp = (
            f"{format_length_mm(pri_m.long_axis_mm, prefs)} x {format_length_mm(pri_m.short_axis_mm, prefs)}"
        )
        pct_str = f", {long_pct:+.1f}%" if long_pct is not None else ", previously unmeasured"
        citation = f"({prefix}previously {pri_disp} on {prior.study_date}{pct_str})"
        return LongitudinalDelta(
            current_marking_id=current.marking_id,
            prior_marking_id=prior.prior_marking_id,
            prior_study_date=prior.study_date,
            metric="long_axis_mm",
            current_value=cur_m.long_axis_mm,
            prior_value=pri_m.long_axis_mm,
            unit="mm",
            abs_delta=long_abs,
            pct_delta=long_pct,
            is_previously_unmeasured=pri_m.long_axis_mm == 0,
            secondary_short_axis_abs_delta=short_abs,
            secondary_short_axis_pct_delta=short_pct,
            formatted_citation=citation,
        )

    # 2. Linear mm comparison (handles mixed cm/mm seamlessly)
    if cur_mm is not None and pri_mm is not None:
        abs_delta = round(cur_mm - pri_mm, 3)
        if pri_mm == 0:
            pct_delta = None
            citation = f"({prefix}new / previously unmeasured on {prior.study_date})"
        else:
            pct_delta = round((abs_delta / pri_mm) * 100.0, 1)
            pri_disp = format_length_mm(pri_mm, prefs)
            citation = f"({prefix}previously {pri_disp} on {prior.study_date}, {pct_delta:+.1f}%)"
        return LongitudinalDelta(
            current_marking_id=current.marking_id,
            prior_marking_id=prior.prior_marking_id,
            prior_study_date=prior.study_date,
            metric="linear_mm",
            current_value=cur_mm,
            prior_value=pri_mm,
            unit="mm",
            abs_delta=abs_delta,
            pct_delta=pct_delta,
            is_previously_unmeasured=pri_mm == 0,
            formatted_citation=citation,
        )

    # 3. ROI Area (mm2) fallback
    if cur_m.area_mm2 is not None and pri_m.area_mm2 is not None:
        abs_delta = round(cur_m.area_mm2 - pri_m.area_mm2, 2)
        pct_delta = round((abs_delta / pri_m.area_mm2) * 100.0, 1) if pri_m.area_mm2 != 0 else None
        pct_str = f", {pct_delta:+.1f}%" if pct_delta is not None else ", previously unmeasured"
        citation = f"({prefix}previously {pri_m.area_mm2:.1f} mm2 on {prior.study_date}{pct_str})"
        return LongitudinalDelta(
            current_marking_id=current.marking_id,
            prior_marking_id=prior.prior_marking_id,
            prior_study_date=prior.study_date,
            metric="area_mm2",
            current_value=cur_m.area_mm2,
            prior_value=pri_m.area_mm2,
            unit="mm2",
            abs_delta=abs_delta,
            pct_delta=pct_delta,
            is_previously_unmeasured=pri_m.area_mm2 == 0,
            formatted_citation=citation,
        )

    # 4. ROI Mean HU fallback
    if cur_m.mean_hu is not None and pri_m.mean_hu is not None:
        abs_delta = round(cur_m.mean_hu - pri_m.mean_hu, 1)
        citation = f"({prefix}previously {pri_m.mean_hu:.0f} HU on {prior.study_date}, {abs_delta:+.1f} HU)"
        return LongitudinalDelta(
            current_marking_id=current.marking_id,
            prior_marking_id=prior.prior_marking_id,
            prior_study_date=prior.study_date,
            metric="mean_hu",
            current_value=cur_m.mean_hu,
            prior_value=pri_m.mean_hu,
            unit="HU",
            abs_delta=abs_delta,
            pct_delta=None,
            is_previously_unmeasured=False,
            formatted_citation=citation,
        )

    raise ValueError("Incompatible measurement types between current and prior markings.")
