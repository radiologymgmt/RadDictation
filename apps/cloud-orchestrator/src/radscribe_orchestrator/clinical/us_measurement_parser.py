"""Deterministic GE LOGIQ E10 Ultrasound measurement table & worksheet parser + math/mismatch QA.

Strictly Non-SaMD:
- Only parses machine-printed alphanumeric measurement summaries (GE LOGIQ E10 B Mode / Doppler / OB tables),
  sonographer preliminary worksheets, or DICOM SR values.
- Never analyzes ultrasound diagnostic image pixels.
- Runs <1ms ellipsoid math checks and scanner-vs-worksheet discrepancy flags for clinician review.
"""

from __future__ import annotations

import re
from typing import Optional

from radscribe_schemas import (
    DeltaMeasurement,
    FieldState,
    Laterality,
    StyleProfile,
    USDiscrepancyFlag,
    USMeasurementBatchEvent,
    USMeasurementRow,
)

from .templates import ClinicalTemplateDef

_PAGE_RE = re.compile(r"\bPage\s+(\d+)\s*/\s*(\d+)\b", re.IGNORECASE)
_SERIES_IMG_RE = re.compile(r"\b(Se\s*\d+)\b.*?\b(Im\s*\d+)\b", re.IGNORECASE | re.DOTALL)
_VALUE_UNIT_RE = re.compile(r"(\d+(?:\.\d+)?|\.\d+)\s*(cm/s|cm|mm|ml|mL|cc|bpm|g|%)\b", re.IGNORECASE)

# Canonical GE LOGIQ E10 parameter alias patterns -> (canonical_key, default_unit)
_GE_PARAM_ALIASES: list[tuple[re.Pattern[str], str, str]] = [
    # Aorta
    (re.compile(r"^(?:ao|aorta)\s*prox(?:\s*ap)?$", re.IGNORECASE), "aorta_prox_ap", "cm"),
    (re.compile(r"^(?:ao|aorta)\s*mid(?:\s*ap)?$", re.IGNORECASE), "aorta_mid_ap", "cm"),
    (re.compile(r"^(?:ao|aorta)\s*dist(?:al)?(?:\s*ap)?$", re.IGNORECASE), "aorta_dist_ap", "cm"),
    # Liver & Biliary
    (re.compile(r"^liver\s*(?:l|len|length)$", re.IGNORECASE), "liver_l", "cm"),
    (re.compile(r"^(?:gb|gallbladder)\s*wall(?:\s*thick(?:ness)?)?$", re.IGNORECASE), "gb_wall", "mm"),
    (re.compile(r"^cbd(?:\s*(?:porta|prox|mid|dist|diam|diameter))?$", re.IGNORECASE), "cbd", "mm"),
    # Spleen
    (re.compile(r"^spleen\s*(?:l|len|length)$", re.IGNORECASE), "spleen_l", "cm"),
    (re.compile(r"^spleen\s*(?:h|height|ap)$", re.IGNORECASE), "spleen_h", "cm"),
    (re.compile(r"^spleen\s*(?:w|width|trv)$", re.IGNORECASE), "spleen_w", "cm"),
    (re.compile(r"^spleen\s*(?:vol|volume)$", re.IGNORECASE), "spleen_vol", "mL"),
    # Right Kidney
    (re.compile(r"^(?:rt|right|r)\s*(?:renal|kidney|kid)\s*(?:l|len|length)$", re.IGNORECASE), "rt_renal_l", "cm"),
    (re.compile(r"^(?:rt|right|r)\s*(?:renal|kidney|kid)\s*(?:h|height|ap)$", re.IGNORECASE), "rt_renal_h", "cm"),
    (re.compile(r"^(?:rt|right|r)\s*(?:renal|kidney|kid)\s*(?:w|width|trv)$", re.IGNORECASE), "rt_renal_w", "cm"),
    (re.compile(r"^(?:rt|right|r)\s*(?:renal|kidney|kid)\s*(?:vol|volume)$", re.IGNORECASE), "rt_renal_vol", "mL"),
    # Left Kidney
    (re.compile(r"^(?:lt|left|l)\s*(?:renal|kidney|kid)\s*(?:l|len|length)$", re.IGNORECASE), "lt_renal_l", "cm"),
    (re.compile(r"^(?:lt|left|l)\s*(?:renal|kidney|kid)\s*(?:h|height|ap)$", re.IGNORECASE), "lt_renal_h", "cm"),
    (re.compile(r"^(?:lt|left|l)\s*(?:renal|kidney|kid)\s*(?:w|width|trv)$", re.IGNORECASE), "lt_renal_w", "cm"),
    (re.compile(r"^(?:lt|left|l)\s*(?:renal|kidney|kid)\s*(?:vol|volume)$", re.IGNORECASE), "lt_renal_vol", "mL"),
    # Bladder / PVR
    (re.compile(r"^(?:pre[\s-]?void|bladder\s*pre)\s*(?:vol|volume)?$", re.IGNORECASE), "bladder_pre_vol", "mL"),
    (re.compile(r"^(?:post[\s-]?void|pvr|bladder\s*post|residual)\s*(?:vol|volume)?$", re.IGNORECASE), "bladder_post_vol", "mL"),
    # Pelvis (Uterus, Endometrium, Ovaries)
    (re.compile(r"^(?:ut|uterus)\s*(?:l|len|length)$", re.IGNORECASE), "uterus_l", "cm"),
    (re.compile(r"^(?:ut|uterus)\s*(?:h|height|ap)$", re.IGNORECASE), "uterus_h", "cm"),
    (re.compile(r"^(?:ut|uterus)\s*(?:w|width|trv)$", re.IGNORECASE), "uterus_w", "cm"),
    (re.compile(r"^(?:ut|uterus)\s*(?:vol|volume)$", re.IGNORECASE), "uterus_vol", "mL"),
    (re.compile(r"^(?:endo|endometrium|endometrial\s*stripe|ems)(?:\s*thick(?:ness)?)?$", re.IGNORECASE), "endometrium", "mm"),
    (re.compile(r"^(?:rt|right|r)\s*(?:ov|ovary|ovarian)\s*(?:l|len|length)$", re.IGNORECASE), "rt_ovary_l", "cm"),
    (re.compile(r"^(?:rt|right|r)\s*(?:ov|ovary|ovarian)\s*(?:h|height|ap)$", re.IGNORECASE), "rt_ovary_h", "cm"),
    (re.compile(r"^(?:rt|right|r)\s*(?:ov|ovary|ovarian)\s*(?:w|width|trv)$", re.IGNORECASE), "rt_ovary_w", "cm"),
    (re.compile(r"^(?:rt|right|r)\s*(?:ov|ovary|ovarian)\s*(?:vol|volume)$", re.IGNORECASE), "rt_ovary_vol", "mL"),
    (re.compile(r"^(?:lt|left|l)\s*(?:ov|ovary|ovarian)\s*(?:l|len|length)$", re.IGNORECASE), "lt_ovary_l", "cm"),
    (re.compile(r"^(?:lt|left|l)\s*(?:ov|ovary|ovarian)\s*(?:h|height|ap)$", re.IGNORECASE), "lt_ovary_h", "cm"),
    (re.compile(r"^(?:lt|left|l)\s*(?:ov|ovary|ovarian)\s*(?:w|width|trv)$", re.IGNORECASE), "lt_ovary_w", "cm"),
    (re.compile(r"^(?:lt|left|l)\s*(?:ov|ovary|ovarian)\s*(?:vol|volume)$", re.IGNORECASE), "lt_ovary_vol", "mL"),
    # Thyroid
    (re.compile(r"^(?:rt|right|r)\s*(?:thy|thyroid|lobe)\s*(?:l|len|length)$", re.IGNORECASE), "rt_thyroid_l", "cm"),
    (re.compile(r"^(?:rt|right|r)\s*(?:thy|thyroid|lobe)\s*(?:h|height|ap)$", re.IGNORECASE), "rt_thyroid_h", "cm"),
    (re.compile(r"^(?:rt|right|r)\s*(?:thy|thyroid|lobe)\s*(?:w|width|trv)$", re.IGNORECASE), "rt_thyroid_w", "cm"),
    (re.compile(r"^(?:rt|right|r)\s*(?:thy|thyroid|lobe)\s*(?:vol|volume)$", re.IGNORECASE), "rt_thyroid_vol", "mL"),
    (re.compile(r"^(?:lt|left|l)\s*(?:thy|thyroid|lobe)\s*(?:l|len|length)$", re.IGNORECASE), "lt_thyroid_l", "cm"),
    (re.compile(r"^(?:lt|left|l)\s*(?:thy|thyroid|lobe)\s*(?:h|height|ap)$", re.IGNORECASE), "lt_thyroid_h", "cm"),
    (re.compile(r"^(?:lt|left|l)\s*(?:thy|thyroid|lobe)\s*(?:w|width|trv)$", re.IGNORECASE), "lt_thyroid_w", "cm"),
    (re.compile(r"^(?:lt|left|l)\s*(?:thy|thyroid|lobe)\s*(?:vol|volume)$", re.IGNORECASE), "lt_thyroid_vol", "mL"),
    (re.compile(r"^isthmus(?:\s*(?:ap|thick|thickness))?$", re.IGNORECASE), "isthmus_ap", "mm"),
    # Carotid Duplex Doppler
    (re.compile(r"^(?:rt|right|r)\s*cca\s*psv$", re.IGNORECASE), "rt_cca_psv", "cm/s"),
    (re.compile(r"^(?:rt|right|r)\s*cca\s*edv$", re.IGNORECASE), "rt_cca_edv", "cm/s"),
    (re.compile(r"^(?:rt|right|r)\s*ica\s*(?:prox|mid|dist)?\s*psv$", re.IGNORECASE), "rt_ica_psv", "cm/s"),
    (re.compile(r"^(?:rt|right|r)\s*ica\s*(?:prox|mid|dist)?\s*edv$", re.IGNORECASE), "rt_ica_edv", "cm/s"),
    (re.compile(r"^(?:rt|right|r)\s*ica\s*/\s*cca(?:\s*ratio)?$", re.IGNORECASE), "rt_ica_cca_ratio", "ratio"),
    (re.compile(r"^(?:lt|left|l)\s*cca\s*psv$", re.IGNORECASE), "lt_cca_psv", "cm/s"),
    (re.compile(r"^(?:lt|left|l)\s*cca\s*edv$", re.IGNORECASE), "lt_cca_edv", "cm/s"),
    (re.compile(r"^(?:lt|left|l)\s*ica\s*(?:prox|mid|dist)?\s*psv$", re.IGNORECASE), "lt_ica_psv", "cm/s"),
    (re.compile(r"^(?:lt|left|l)\s*ica\s*(?:prox|mid|dist)?\s*edv$", re.IGNORECASE), "lt_ica_edv", "cm/s"),
    (re.compile(r"^(?:lt|left|l)\s*ica\s*/\s*cca(?:\s*ratio)?$", re.IGNORECASE), "lt_ica_cca_ratio", "ratio"),
    # Scrotal / Testicular
    (re.compile(r"^(?:rt|right|r)\s*(?:test|testis|testicle)\s*(?:l|len|length)$", re.IGNORECASE), "rt_testis_l", "cm"),
    (re.compile(r"^(?:rt|right|r)\s*(?:test|testis|testicle)\s*(?:h|height|ap)$", re.IGNORECASE), "rt_testis_h", "cm"),
    (re.compile(r"^(?:rt|right|r)\s*(?:test|testis|testicle)\s*(?:w|width|trv)$", re.IGNORECASE), "rt_testis_w", "cm"),
    (re.compile(r"^(?:rt|right|r)\s*(?:test|testis|testicle)\s*(?:vol|volume)$", re.IGNORECASE), "rt_testis_vol", "mL"),
    (re.compile(r"^(?:lt|left|l)\s*(?:test|testis|testicle)\s*(?:l|len|length)$", re.IGNORECASE), "lt_testis_l", "cm"),
    (re.compile(r"^(?:lt|left|l)\s*(?:test|testis|testicle)\s*(?:h|height|ap)$", re.IGNORECASE), "lt_testis_h", "cm"),
    (re.compile(r"^(?:lt|left|l)\s*(?:test|testis|testicle)\s*(?:w|width|trv)$", re.IGNORECASE), "lt_testis_w", "cm"),
    (re.compile(r"^(?:lt|left|l)\s*(?:test|testis|testicle)\s*(?:vol|volume)$", re.IGNORECASE), "lt_testis_vol", "mL"),
    # OB Biometry
    (re.compile(r"^bpd$", re.IGNORECASE), "ob_bpd", "cm"),
    (re.compile(r"^hc$", re.IGNORECASE), "ob_hc", "cm"),
    (re.compile(r"^ac$", re.IGNORECASE), "ob_ac", "cm"),
    (re.compile(r"^fl$", re.IGNORECASE), "ob_fl", "cm"),
    (re.compile(r"^fhr$", re.IGNORECASE), "ob_fhr", "bpm"),
    (re.compile(r"^(?:afi|amniotic\s*fluid\s*index)$", re.IGNORECASE), "ob_afi", "cm"),
    (re.compile(r"^(?:cx|cervix|cervical\s*length)$", re.IGNORECASE), "ob_cervix_l", "cm"),
]


def _normalize_unit(raw_unit: str, fallback: str) -> str:
    low = raw_unit.lower().strip()
    if low == "ml":
        return "mL"
    if low in ("cm", "mm", "cc", "cm/s", "bpm", "ratio"):
        return low
    return fallback


def _match_canonical_key(raw_label: str) -> Optional[tuple[str, str]]:
    clean = re.sub(r"[:]+$", "", raw_label).strip()
    clean = re.sub(r"\s+", " ", clean)
    for pattern, key, default_unit in _GE_PARAM_ALIASES:
        if pattern.match(clean):
            return key, default_unit
    return None


def parse_ge_logiq_e10_table_text(
    raw_text: str,
    *,
    source: str = "ge_logiq_e10_ocr",
    ocr_latency_ms: float = 0.0,
) -> USMeasurementBatchEvent:
    """Parse GE LOGIQ E10 B-Mode / Doppler / OB measurement summary text (Page 1/2, Page 2/2, etc.)."""
    page_num, total_pages = 1, 1
    m_page = _PAGE_RE.search(raw_text)
    if m_page:
        page_num = max(1, int(m_page.group(1)))
        total_pages = max(page_num, int(m_page.group(2)))

    series_label: Optional[str] = None
    image_label: Optional[str] = None
    m_si = _SERIES_IMG_RE.search(raw_text)
    if m_si:
        series_label = re.sub(r"\s+", "", m_si.group(1))
        image_label = re.sub(r"\s+", "", m_si.group(2))

    rows: list[USMeasurementRow] = []
    seen_keys: set[str] = set()

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        # Match "<Label>   <Value> <Unit>  [m1 ...] [Avg.]"
        m_val = _VALUE_UNIT_RE.search(line)
        if not m_val:
            # Handle ratio rows without units (e.g. "Rt ICA/CCA Ratio   1.42")
            m_ratio = re.match(r"^((?:rt|right|r|lt|left|l)\s*ica\s*/\s*cca(?:\s*ratio)?)\s+(\d+(?:\.\d+)?)", line, re.IGNORECASE)
            if m_ratio:
                matched = _match_canonical_key(m_ratio.group(1))
                if matched and matched[0] not in seen_keys:
                    seen_keys.add(matched[0])
                    rows.append(
                        USMeasurementRow(
                            raw_label=m_ratio.group(1).strip(),
                            canonical_key=matched[0],
                            value=float(m_ratio.group(2)),
                            unit="ratio",
                            page_number=page_num,
                            source=source if source in ("ge_logiq_e10_ocr", "tech_worksheet", "dicom_sr") else "ge_logiq_e10_ocr",  # type: ignore[arg-type]
                        )
                    )
            continue

        label_part = line[: m_val.start()].strip()
        matched = _match_canonical_key(label_part)
        if not matched:
            continue
        canon_key, default_unit = matched
        if canon_key in seen_keys:
            continue
        seen_keys.add(canon_key)
        unit = _normalize_unit(m_val.group(2), default_unit)
        method = "Avg." if "avg" in line[m_val.end() :].lower() else None
        rows.append(
            USMeasurementRow(
                raw_label=label_part,
                canonical_key=canon_key,
                value=float(m_val.group(1)),
                unit=unit,  # type: ignore[arg-type]
                method=method,
                page_number=page_num,
                source=source if source in ("ge_logiq_e10_ocr", "tech_worksheet", "dicom_sr") else "ge_logiq_e10_ocr",  # type: ignore[arg-type]
            )
        )

    return USMeasurementBatchEvent(
        vendor="GE_LOGIQ_E10",
        source=source if source in ("ge_logiq_e10_ocr", "tech_worksheet", "dicom_sr") else "ge_logiq_e10_ocr",  # type: ignore[arg-type]
        page_number=page_num,
        total_pages=total_pages,
        series_label=series_label,
        image_label=image_label,
        rows=rows,
        ocr_latency_ms=ocr_latency_ms,
    )


def parse_sonographer_worksheet_text(raw_text: str) -> USMeasurementBatchEvent:
    """Parse structured Sonographer Preliminary Worksheet text/PDF (e.g., US ABD COMPLETE)."""
    rows: list[USMeasurementRow] = []
    section = ""

    def add(label: str, key: str, val: float, unit: str) -> None:
        if any(r.canonical_key == key for r in rows):
            return
        rows.append(
            USMeasurementRow(
                raw_label=label,
                canonical_key=key,
                value=val,
                unit=_normalize_unit(unit, "cm"),  # type: ignore[arg-type]
                page_number=1,
                source="tech_worksheet",
            )
        )

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        low = line.lower()
        if not line:
            continue
        if low.startswith("aorta"):
            section = "aorta"
        elif low.startswith("liver"):
            section = "liver"
        elif low.startswith("gallbladder") or low.startswith("cbd"):
            section = "gb"
        elif low.startswith("right kidney"):
            section = "rt_renal"
        elif low.startswith("left kidney"):
            section = "lt_renal"
        elif low.startswith("spleen"):
            section = "spleen"
        elif low.startswith("uterus"):
            section = "uterus"
        elif low.startswith("right ovary"):
            section = "rt_ovary"
        elif low.startswith("left ovary"):
            section = "lt_ovary"
        elif low.startswith("right lobe") or low.startswith("right thyroid"):
            section = "rt_thyroid"
        elif low.startswith("left lobe") or low.startswith("left thyroid"):
            section = "lt_thyroid"

        # Aorta Prox/Mid/Dist line
        if section == "aorta" or "prox:" in low:
            for tag, key in (("prox", "aorta_prox_ap"), ("mid", "aorta_mid_ap"), ("dist", "aorta_dist_ap")):
                m = re.search(rf"\b{tag}\s*[:]\s*(\d+(?:\.\d+)?|\.\d+)\s*(cm|mm)\b", line, re.IGNORECASE)
                if m:
                    add(f"Aorta {tag.title()}", key, float(m.group(1)), m.group(2))

        # Liver length
        if section == "liver":
            m = re.search(r"\blength\s*[:]\s*(\d+(?:\.\d+)?|\.\d+)\s*(cm|mm)\b", line, re.IGNORECASE)
            if m:
                add("Liver Length", "liver_l", float(m.group(1)), m.group(2))

        # Gallbladder wall + CBD
        if section == "gb" or "wall thickness" in low or "cbd:" in low:
            m_gb = re.search(r"wall\s*thickness\s*[:]\s*(\d+(?:\.\d+)?|\.\d+)\s*(cm|mm)\b", line, re.IGNORECASE)
            if m_gb:
                add("GB Wall Thickness", "gb_wall", float(m_gb.group(1)), m_gb.group(2))
            m_cbd = re.search(r"\bcbd\s*[:]\s*(\d+(?:\.\d+)?|\.\d+)\s*(cm|mm)\b", line, re.IGNORECASE)
            if m_cbd:
                val = float(m_cbd.group(1))
                u = m_cbd.group(2).lower()
                # Convert cm -> mm for canonical comparison with GE LOGIQ E10 CBD (mm)
                if u == "cm":
                    val, u = round(val * 10.0, 2), "mm"
                add("CBD", "cbd", val, u)

        # 3D Size: L x H x W cm + optional Volume: V cc/mL
        if section in ("rt_renal", "lt_renal", "spleen", "uterus", "rt_ovary", "lt_ovary", "rt_thyroid", "lt_thyroid"):
            m_sz = re.search(
                r"size\s*[:]\s*(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*(cm|mm)\b",
                line,
                re.IGNORECASE,
            )
            if m_sz:
                add(f"{section} L", f"{section}_l", float(m_sz.group(1)), m_sz.group(4))
                add(f"{section} H", f"{section}_h", float(m_sz.group(2)), m_sz.group(4))
                add(f"{section} W", f"{section}_w", float(m_sz.group(3)), m_sz.group(4))
            m_vol = re.search(r"vol(?:ume)?\s*[:]\s*(\d+(?:\.\d+)?)\s*(cc|ml|mL)\b", line, re.IGNORECASE)
            if m_vol:
                add(f"{section} Vol", f"{section}_vol", float(m_vol.group(1)), m_vol.group(2))

    return USMeasurementBatchEvent(
        vendor="GE_LOGIQ_E10",
        source="tech_worksheet",
        page_number=1,
        total_pages=1,
        rows=rows,
    )


def _to_cm(val: float, unit: str) -> float:
    return val / 10.0 if unit == "mm" else val


def _fmt_num(val: float, decimals: int) -> str:
    return f"{val:.{decimals}f}"


def check_us_discrepancies(
    all_rows: list[USMeasurementRow],
    template: ClinicalTemplateDef,
) -> list[USDiscrepancyFlag]:
    """Run <1ms ellipsoid math checks and GE LOGIQ E10 vs. Tech Worksheet mismatch checks."""
    flags: list[USDiscrepancyFlag] = []
    field_ids = {f.field_id for f in template.fields}

    # Partition rows by source (GE scanner/SR primary vs tech worksheet comparison)
    scanner_map: dict[str, USMeasurementRow] = {}
    worksheet_map: dict[str, USMeasurementRow] = {}
    for row in all_rows:
        if row.source == "tech_worksheet":
            worksheet_map[row.canonical_key] = row
        else:
            scanner_map[row.canonical_key] = row

    # 1. Ellipsoid volume sanity check on scanner rows (0.523 * L * H * W ~= Vol)
    ellipsoid_organs = [
        ("spleen", "Spleen", "spleen"),
        ("rt_renal", "Right Kidney", "right_kidney"),
        ("lt_renal", "Left Kidney", "left_kidney"),
        ("uterus", "Uterus", "uterus"),
        ("rt_ovary", "Right Ovary", "right_ovary"),
        ("lt_ovary", "Left Ovary", "left_ovary"),
        ("rt_thyroid", "Right Thyroid Lobe", "right_lobe"),
        ("lt_thyroid", "Left Thyroid Lobe", "left_lobe"),
        ("rt_testis", "Right Testis", "right_testis"),
        ("lt_testis", "Left Testis", "left_testis"),
    ]
    for prefix, label, fid in ellipsoid_organs:
        r_l = scanner_map.get(f"{prefix}_l")
        r_h = scanner_map.get(f"{prefix}_h")
        r_w = scanner_map.get(f"{prefix}_w")
        r_v = scanner_map.get(f"{prefix}_vol")
        if r_l and r_h and r_w and r_v and r_v.value > 0:
            calc = 0.523 * _to_cm(r_l.value, r_l.unit) * _to_cm(r_h.value, r_h.unit) * _to_cm(r_w.value, r_w.unit)
            rel_err = abs(calc - r_v.value) / max(r_v.value, 1.0)
            if rel_err > 0.15:
                flags.append(
                    USDiscrepancyFlag(
                        organ_key=prefix,
                        field_id=fid if fid in field_ids else template.fields[0].field_id,
                        kind="ellipsoid_math",
                        message=(
                            f"{label} volume ({r_v.value:.1f} {r_v.unit}) differs from ellipsoid L×H×W calculation "
                            f"(~{calc:.1f} mL). Verify decimal OCR."
                        ),
                        scanner_value=f"{r_l.value} x {r_h.value} x {r_w.value} cm (Vol {r_v.value} {r_v.unit})",
                        comparison_value=f"Calculated ~{calc:.1f} mL",
                    )
                )

    # 2. GE LOGIQ E10 vs. Tech Worksheet discrepancy check (catches human copy/paste typos like Lt Renal 4.1x6.7 vs 6.35x6.20!)
    key_to_field = {
        "aorta": ("Aorta", "aorta_ivc"),
        "liver": ("Liver", "liver"),
        "gb": ("Gallbladder", "gallbladder_cbd"),
        "cbd": ("CBD", "gallbladder_cbd"),
        "rt_renal": ("Right Kidney", "right_kidney"),
        "lt_renal": ("Left Kidney", "left_kidney"),
        "spleen": ("Spleen", "spleen"),
        "uterus": ("Uterus", "uterus"),
        "rt_ovary": ("Right Ovary", "right_ovary"),
        "lt_ovary": ("Left Ovary", "left_ovary"),
        "rt_thyroid": ("Right Thyroid Lobe", "right_lobe"),
        "lt_thyroid": ("Left Thyroid Lobe", "left_lobe"),
    }
    for key, ws_row in worksheet_map.items():
        sc_row = scanner_map.get(key)
        if not sc_row:
            continue
        sc_cm = _to_cm(sc_row.value, sc_row.unit) if sc_row.unit in ("cm", "mm") else sc_row.value
        ws_cm = _to_cm(ws_row.value, ws_row.unit) if ws_row.unit in ("cm", "mm") else ws_row.value
        tol = 0.35 if sc_row.unit in ("cm", "mm") else max(5.0, sc_cm * 0.1)
        if abs(sc_cm - ws_cm) > tol:
            prefix = next((p for p in key_to_field if key.startswith(p)), "spleen")
            organ_label, target_fid = key_to_field.get(prefix, (key, template.fields[0].field_id))
            flags.append(
                USDiscrepancyFlag(
                    organ_key=key,
                    field_id=target_fid if target_fid in field_ids else template.fields[0].field_id,
                    kind="worksheet_mismatch",
                    message=(
                        f"{organ_label} ({sc_row.raw_label}): GE LOGIQ E10 reads {sc_row.value:g} {sc_row.unit}, "
                        f"but Tech Worksheet says {ws_row.value:g} {ws_row.unit}. Report populated with GE LOGIQ E10 value."
                    ),
                    scanner_value=f"{sc_row.value:g} {sc_row.unit}",
                    comparison_value=f"{ws_row.value:g} {ws_row.unit}",
                )
            )

    return flags


def apply_us_measurements_to_fields(
    *,
    template: ClinicalTemplateDef,
    current_fields: dict[str, FieldState],
    all_rows: list[USMeasurementRow],
    style_profile: StyleProfile,
    utterance_id: str,
) -> tuple[dict[str, FieldState], list[str]]:
    """Deterministically populate Ultrasound template fields from GE LOGIQ E10 measurements.

    Non-destructive: never overwrites fields already manually dictated/edited by the radiologist
    (unless previously populated by GE LOGIQ E10 auto-import, which refreshes cleanly when Page 2/2 arrives).
    """
    dec = style_profile.us_decimal_places
    vol_unit = style_profile.us_volume_unit

    # Prefer GE LOGIQ E10 / DICOM SR rows over tech worksheet rows when both exist
    merged: dict[str, USMeasurementRow] = {}
    for row in all_rows:
        if row.source == "tech_worksheet" and row.canonical_key in merged:
            continue
        merged[row.canonical_key] = row

    def f_cm(key: str) -> Optional[str]:
        r = merged.get(key)
        if not r:
            return None
        v = _to_cm(r.value, r.unit)
        return f"{_fmt_num(v, dec)} cm"

    def f_mm(key: str) -> Optional[str]:
        r = merged.get(key)
        if not r:
            return None
        v = r.value * 10.0 if r.unit == "cm" else r.value
        return f"{_fmt_num(v, dec)} mm"

    def f_vol(key: str) -> Optional[str]:
        r = merged.get(key)
        if not r:
            return None
        return f"{_fmt_num(r.value, dec)} {vol_unit}"

    def f_3d(prefix: str) -> tuple[Optional[str], list[DeltaMeasurement]]:
        rl, rh, rw, rv = (
            merged.get(f"{prefix}_l"),
            merged.get(f"{prefix}_h"),
            merged.get(f"{prefix}_w"),
            merged.get(f"{prefix}_vol"),
        )
        meas: list[DeltaMeasurement] = []
        parts: list[str] = []
        if rl and rh and rw:
            parts.append(
                f"{_fmt_num(_to_cm(rl.value, rl.unit), dec)} x {_fmt_num(_to_cm(rh.value, rh.unit), dec)} x {_fmt_num(_to_cm(rw.value, rw.unit), dec)} cm"
            )
            meas.extend(
                [
                    DeltaMeasurement(value=round(_to_cm(rl.value, rl.unit), dec), unit="cm", dimension_label="L"),
                    DeltaMeasurement(value=round(_to_cm(rh.value, rh.unit), dec), unit="cm", dimension_label="H"),
                    DeltaMeasurement(value=round(_to_cm(rw.value, rw.unit), dec), unit="cm", dimension_label="W"),
                ]
            )
        elif rl:
            parts.append(f"{_fmt_num(_to_cm(rl.value, rl.unit), dec)} cm in length")
            meas.append(DeltaMeasurement(value=round(_to_cm(rl.value, rl.unit), dec), unit="cm", dimension_label="L"))
        if rv:
            parts.append(f"(volume {_fmt_num(rv.value, dec)} {vol_unit})")
        return (" ".join(parts) if parts else None), meas

    # Candidate formatted text per field_id across ALL 9 Ultrasound templates
    updates: dict[str, tuple[str, list[DeltaMeasurement], bool]] = {}

    # 1. Aorta & IVC
    ao_parts = []
    ao_meas: list[DeltaMeasurement] = []
    for k, lbl in (("aorta_prox_ap", "proximal"), ("aorta_mid_ap", "mid"), ("aorta_dist_ap", "distal")):
        s = f_cm(k)
        if s:
            ao_parts.append(f"{lbl} {s}")
            ao_meas.append(DeltaMeasurement(value=round(_to_cm(merged[k].value, merged[k].unit), dec), unit="cm", dimension_label=lbl))
    if ao_parts:
        max_ao = max(_to_cm(merged[k].value, merged[k].unit) for k in ("aorta_prox_ap", "aorta_mid_ap", "aorta_dist_ap") if k in merged)
        abn = max_ao >= 3.0
        ao_tail = "Aortic dilatation/aneurysm present." if abn else "Normal caliber abdominal aorta without aneurysm."
        updates["aorta_ivc"] = (f"Abdominal aorta AP diameter measures {', '.join(ao_parts)}. {ao_tail}", ao_meas, abn)

    # 2. Liver
    if "liver_l" in merged:
        liv_cm = _to_cm(merged["liver_l"].value, merged["liver_l"].unit)
        abn = liv_cm >= 16.0
        updates["liver"] = (
            f"Liver measures {_fmt_num(liv_cm, dec)} cm in length. Normal hepatic echogenicity without focal hepatic mass. Main portal vein demonstrates hepatopetal flow. No intrahepatic biliary ductal dilatation.",
            [DeltaMeasurement(value=round(liv_cm, dec), unit="cm", dimension_label="L")],
            abn,
        )

    # 3. Gallbladder & CBD
    gb_parts: list[str] = []
    gb_meas: list[DeltaMeasurement] = []
    gb_abn = False
    if "gb_wall" in merged:
        w_mm = merged["gb_wall"].value * 10.0 if merged["gb_wall"].unit == "cm" else merged["gb_wall"].value
        gb_parts.append(f"Gallbladder wall measures {_fmt_num(w_mm, dec)} mm without pericholecystic fluid or gallstones.")
        gb_meas.append(DeltaMeasurement(value=round(w_mm, dec), unit="mm", dimension_label="Wall"))
        if w_mm > 3.0:
            gb_abn = True
    if "cbd" in merged:
        c_mm = merged["cbd"].value * 10.0 if merged["cbd"].unit == "cm" else merged["cbd"].value
        gb_parts.append(f"Common bile duct measures {_fmt_num(c_mm, dec)} mm.")
        gb_meas.append(DeltaMeasurement(value=round(c_mm, dec), unit="mm", dimension_label="CBD"))
        if c_mm > 7.0:
            gb_abn = True
    if gb_parts:
        updates["gallbladder_cbd"] = (" ".join(gb_parts), gb_meas, gb_abn)

    # 4. Spleen
    sp_txt, sp_meas = f_3d("spleen")
    if sp_txt:
        sp_abn = ("spleen_l" in merged and _to_cm(merged["spleen_l"].value, merged["spleen_l"].unit) > 13.0) or (
            "spleen_vol" in merged and merged["spleen_vol"].value > 400.0
        )
        sp_note = "Mildly enlarged spleen." if sp_abn else "Normal splenic echotexture without focal lesion."
        updates["spleen"] = (f"Spleen measures {sp_txt}. {sp_note}", sp_meas, sp_abn)

    # 5. Right & Left Kidneys
    for prefix, fid, name in (("rt_renal", "right_kidney", "Right kidney"), ("lt_renal", "left_kidney", "Left kidney")):
        k_txt, k_meas = f_3d(prefix)
        if k_txt:
            updates[fid] = (
                f"{name} measures {k_txt}. Normal cortical echogenicity without hydronephrosis, shadowing calculus, or solid renal mass.",
                k_meas,
                False,
            )

    # 6. Bladder & PVR
    bl_parts: list[str] = []
    if "bladder_pre_vol" in merged:
        bl_parts.append(f"Pre-void bladder volume measures {f_vol('bladder_pre_vol')}.")
    if "bladder_post_vol" in merged:
        bl_parts.append(f"Post-void residual volume measures {f_vol('bladder_post_vol')}.")
    if bl_parts:
        pvr_abn = "bladder_post_vol" in merged and merged["bladder_post_vol"].value > 100.0
        updates["bladder"] = (
            f"{' '.join(bl_parts)} Urinary bladder wall is normal without mass or calculus. Bilateral ureteral jets present.",
            [],
            pvr_abn,
        )

    # 7. Pelvis (Uterus, Endometrium, Ovaries)
    ut_txt, ut_meas = f_3d("uterus")
    if ut_txt:
        updates["uterus"] = (f"Uterus measures {ut_txt}. Homogeneous myometrial echotexture without discrete fibroid.", ut_meas, False)
    if "endometrium" in merged:
        em_mm = merged["endometrium"].value * 10.0 if merged["endometrium"].unit == "cm" else merged["endometrium"].value
        updates["endometrium"] = (
            f"Endometrial stripe measures {_fmt_num(em_mm, dec)} mm and is homogeneous without focal mass.",
            [DeltaMeasurement(value=round(em_mm, dec), unit="mm", dimension_label="EMS")],
            em_mm > 15.0,
        )
    for prefix, fid, name in (("rt_ovary", "right_ovary", "Right ovary"), ("lt_ovary", "left_ovary", "Left ovary")):
        ov_txt, ov_meas = f_3d(prefix)
        if ov_txt:
            updates[fid] = (f"{name} measures {ov_txt} with preserved arterial and venous Doppler flow. No suspicious adnexal mass.", ov_meas, False)

    # 8. Thyroid
    for prefix, fid, name in (("rt_thyroid", "right_lobe", "Right thyroid lobe"), ("lt_thyroid", "left_lobe", "Left thyroid lobe")):
        th_txt, th_meas = f_3d(prefix)
        if th_txt:
            updates[fid] = (f"{name} measures {th_txt}. Homogeneous echotexture without suspicious nodule.", th_meas, False)
    if "isthmus_ap" in merged:
        is_mm = merged["isthmus_ap"].value * 10.0 if merged["isthmus_ap"].unit == "cm" else merged["isthmus_ap"].value
        updates["isthmus"] = (
            f"Thyroid isthmus measures {_fmt_num(is_mm, dec)} mm AP without discrete nodule.",
            [DeltaMeasurement(value=round(is_mm, dec), unit="mm", dimension_label="AP")],
            False,
        )

    # 9. Carotid Duplex Doppler
    for side, fid, label in (("rt", "right_carotid", "Right"), ("lt", "left_carotid", "Left")):
        c_parts: list[str] = []
        abn = False
        if f"{side}_cca_psv" in merged:
            c_parts.append(f"CCA PSV {merged[f'{side}_cca_psv'].value:.0f} cm/s")
        if f"{side}_ica_psv" in merged:
            psv = merged[f"{side}_ica_psv"].value
            c_parts.append(f"ICA PSV {psv:.0f} cm/s")
            if psv >= 125.0:
                abn = True
        if f"{side}_ica_edv" in merged:
            c_parts.append(f"ICA EDV {merged[f'{side}_ica_edv'].value:.0f} cm/s")
        if f"{side}_ica_cca_ratio" in merged:
            ratio = merged[f"{side}_ica_cca_ratio"].value
            c_parts.append(f"ICA/CCA ratio {ratio:.2f}")
            if ratio >= 2.0:
                abn = True
        if c_parts:
            summary = "Elevated ICA velocities suggesting >= 50% stenosis." if abn else "No hemodynamically significant ICA stenosis (< 50%)."
            updates[fid] = (f"{label} carotid velocities: {', '.join(c_parts)}. {summary}", [], abn)

    # 10. Scrotal / Testicular
    for prefix, fid, name in (("rt_testis", "right_testis", "Right testis"), ("lt_testis", "left_testis", "Left testis")):
        t_txt, t_meas = f_3d(prefix)
        if t_txt:
            updates[fid] = (f"{name} measures {t_txt} with symmetric arterial and venous Doppler flow. Epididymis is unremarkable.", t_meas, False)

    # 11. OB Biometry
    ob_parts: list[str] = []
    for k, lbl in (("ob_bpd", "BPD"), ("ob_hc", "HC"), ("ob_ac", "AC"), ("ob_fl", "FL")):
        if k in merged:
            ob_parts.append(f"{lbl} {f_cm(k)}")
    if ob_parts:
        updates["fetal_biometry"] = (f"Single live intrauterine gestation. Biometry: {', '.join(ob_parts)}.", [], False)
    if "ob_fhr" in merged:
        fhr = merged["ob_fhr"].value
        updates["cardiac_activity"] = (f"Fetal heart rate measures {fhr:.0f} bpm with normal fetal movement.", [], fhr < 110 or fhr > 180)
    pl_parts: list[str] = []
    if "ob_afi" in merged:
        pl_parts.append(f"AFI measures {f_cm('ob_afi')}.")
    if "ob_cervix_l" in merged:
        pl_parts.append(f"Cervical length measures {f_cm('ob_cervix_l')}.")
    if pl_parts:
        updates["placenta_fluid"] = (f"{' '.join(pl_parts)} Placenta without previa.", [], False)

    # Apply non-destructively to matching fields in the active template
    fields = dict(current_fields)
    updated_field_ids: list[str] = []
    tpl_fields = {f.field_id: f for f in template.fields}

    for fid, (text_val, meas_list, is_abn) in updates.items():
        if fid not in tpl_fields:
            continue
        cur = fields.get(fid)
        # Never overwrite manual radiologist dictation; allow refreshing previously GE-imported fields (e.g. Page 1 -> Page 2)
        if cur and cur.is_modified and not (cur.provenance_badge and cur.provenance_badge.startswith("Imported from GE LOGIQ E10")):
            continue
        # Apply any approved hardcoded per-user phrasing replacements
        formatted = text_val
        for old_p, new_p in style_profile.hardcoded_replacements.items():
            if old_p and old_p in formatted:
                formatted = formatted.replace(old_p, new_p)

        fields[fid] = FieldState(
            field_id=fid,
            text=formatted,
            is_abnormal=is_abn,
            is_modified=True,
            laterality=tpl_fields[fid].anatomy_side if tpl_fields[fid].anatomy_side != Laterality.UNSPECIFIED else Laterality.UNSPECIFIED,
            measurements=meas_list,
            source_utterance_ids=list(dict.fromkeys([*(cur.source_utterance_ids if cur else []), utterance_id])),
            provenance_badge="Imported from GE LOGIQ E10 · Verify",
        )
        updated_field_ids.append(fid)

    return fields, updated_field_ids
