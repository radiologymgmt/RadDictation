"""Deterministic-first DICOM SR (TID 1500) and DICOM GSPS annotation parser.

Extracts ONLY human-authored measurements and graphic/text annotations embedded
in DICOM Structured Reports (SOP Class 1.2.840.10008.5.1.4.1.1.88.*) or
Grayscale Softcopy Presentation States (1.2.840.10008.5.1.4.1.1.11.1).
Zero AI cost, zero hallucination, strictly Non-SaMD.
"""

from __future__ import annotations

import io
from typing import Any

from radscribe_schemas import (
    ExtractionMethod,
    MeasurementUnit,
    MeasurementValue,
    PrimitiveType,
    PriorEventType,
    PriorMarkingRecord,
)

from ..math.longitudinal import parse_measurement_text, to_canonical_mm


def _format_dicom_date(raw: str | None) -> str:
    if not raw:
        return "1970-01-01"
    digits = "".join(c for c in str(raw) if c.isdigit())
    if len(digits) == 8:
        return f"{digits[:4]}-{digits[4:6]}-{digits[6:8]}"
    return str(raw)


def _walk_sr_sequence(items: Any, out: list[dict[str, Any]], label_context: str | None = None) -> None:
    if not items:
        return
    for item in items:
        val_type = str(getattr(item, "ValueType", "")).upper()
        concept = ""
        cn_seq = getattr(item, "ConceptNameCodeSequence", None)
        if cn_seq and len(cn_seq) > 0:
            concept = str(getattr(cn_seq[0], "CodeMeaning", "") or "")

        if val_type == "TEXT":
            text_val = str(getattr(item, "TextValue", "") or "").strip()
            if text_val and any(k in concept.lower() for k in ("tracking", "finding", "site", "label", "identifier")):
                label_context = text_val

        if val_type == "NUM":
            measured_seq = getattr(item, "MeasuredValueSequence", None)
            if measured_seq and len(measured_seq) > 0:
                mv = measured_seq[0]
                numeric = getattr(mv, "NumericValue", None)
                unit_seq = getattr(mv, "MeasurementUnitsCodeSequence", None)
                unit_code = "mm"
                if unit_seq and len(unit_seq) > 0:
                    unit_code = str(getattr(unit_seq[0], "CodeValue", "mm") or "mm")
                if numeric is not None:
                    out.append(
                        {
                            "value": float(numeric),
                            "unit": unit_code,
                            "concept": concept or label_context or "DICOM SR Measurement",
                        }
                    )

        nested = getattr(item, "ContentSequence", None)
        if nested:
            _walk_sr_sequence(nested, out, label_context=label_context)


def parse_dicom_prior_bytes(
    dicom_bytes: bytes,
    study_id: str,
    modality: str = "CT_CAP",
    source_artifact_uri: str | None = None,
) -> list[PriorMarkingRecord]:
    """Parse DICOM SR or GSPS bytes into PriorMarkingRecord objects."""
    import pydicom

    ds = pydicom.dcmread(io.BytesIO(dicom_bytes), force=True)
    study_date = _format_dicom_date(getattr(ds, "StudyDate", None))
    series_num = int(ds.SeriesNumber) if getattr(ds, "SeriesNumber", None) is not None else None
    instance_num = int(ds.InstanceNumber) if getattr(ds, "InstanceNumber", None) is not None else None
    sop_class = str(getattr(ds, "SOPClassUID", ""))

    results: list[PriorMarkingRecord] = []

    # 1. DICOM Structured Report (SR)
    if getattr(ds, "ContentSequence", None) or sop_class.startswith("1.2.840.10008.5.1.4.1.1.88"):
        extracted_nums: list[dict[str, Any]] = []
        _walk_sr_sequence(getattr(ds, "ContentSequence", None), extracted_nums)
        for item in extracted_nums:
            unit_raw = item["unit"].strip()
            val = item["value"]
            if unit_raw.lower() == "cm":
                meas = MeasurementValue(
                    raw_text=f"{val:.1f} cm",
                    display_value=val,
                    display_unit=MeasurementUnit.CM,
                    canonical_mm=to_canonical_mm(val, MeasurementUnit.CM),
                    confidence=1.0,
                )
            elif unit_raw.lower() in ("[hnsf'u]", "hu"):
                meas = MeasurementValue(
                    raw_text=f"{val:.0f} HU",
                    display_value=val,
                    display_unit=MeasurementUnit.HU,
                    mean_hu=val,
                    confidence=1.0,
                )
            else:
                meas = MeasurementValue(
                    raw_text=f"{val:.1f} mm",
                    display_value=val,
                    display_unit=MeasurementUnit.MM,
                    canonical_mm=round(val, 4),
                    confidence=1.0,
                )
            results.append(
                PriorMarkingRecord(
                    event_type=PriorEventType.INDEXED,
                    study_id=study_id,
                    study_date=study_date,
                    modality=modality,
                    series_number=series_num,
                    image_number=instance_num,
                    primitive_type=PrimitiveType.LINEAR_CALIPER,
                    measurement=meas,
                    user_label=item["concept"],
                    source_artifact_uri=source_artifact_uri,
                    extraction_method=ExtractionMethod.DICOM_SR,
                    verified=False,
                )
            )

    # 2. DICOM Grayscale Softcopy Presentation State (GSPS)
    if getattr(ds, "GraphicAnnotationSequence", None) or sop_class == "1.2.840.10008.5.1.4.1.1.11.1":
        for ann in getattr(ds, "GraphicAnnotationSequence", []):
            for text_obj in getattr(ann, "TextObjectSequence", []):
                raw_txt = str(getattr(text_obj, "UnformattedTextValue", "") or "").strip()
                if not raw_txt:
                    continue
                meas = parse_measurement_text(raw_txt, confidence=1.0)
                prim = (
                    PrimitiveType.BIDIRECTIONAL_CALIPER
                    if meas.long_axis_mm is not None and meas.short_axis_mm is not None
                    else PrimitiveType.LINEAR_CALIPER
                )
                results.append(
                    PriorMarkingRecord(
                        event_type=PriorEventType.INDEXED,
                        study_id=study_id,
                        study_date=study_date,
                        modality=modality,
                        series_number=series_num,
                        image_number=instance_num,
                        primitive_type=prim,
                        measurement=meas,
                        user_label=raw_txt,
                        source_artifact_uri=source_artifact_uri,
                        extraction_method=ExtractionMethod.DICOM_GSPS,
                        verified=False,
                    )
                )

    return results
