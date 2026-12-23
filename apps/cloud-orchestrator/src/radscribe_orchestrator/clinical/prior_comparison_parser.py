"""Automatic multi-viewport PACS Prior & Comparison header parser.

User-specified behavior:
- Reads verbatim Exam Name and Date of Service directly from PACS image/viewport headers.
- Uses the EXACT exam name displayed in PACS (never rewritten/abbreviated away).
- Includes ALL exams performed on or prior to the current study date (NO auto-exclusions).
- Enforces local one-way patient-ID hash matching between Monitor 1 and Monitor 2 so another
  patient's study left open on a second monitor is never imported into the active report.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

from radscribe_schemas import PriorComparisonEntry, StyleProfile

_DATE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(\d{4})[-/](\d{1,2})[-/](\d{1,2})\b"), "ymd"),
    (re.compile(r"\b(\d{1,2})[-/](\d{1,2})[-/](\d{4})\b"), "mdy4"),
    (re.compile(r"\b(\d{1,2})[-/](\d{1,2})[-/](\d{2})\b"), "mdy2"),
]


def parse_date_to_iso(raw_date: str) -> Optional[str]:
    """Parse common PACS header date formats into canonical YYYY-MM-DD for chronological sorting."""
    s = raw_date.strip()
    if not s:
        return None
    for pattern, kind in _DATE_PATTERNS:
        m = pattern.search(s)
        if not m:
            continue
        if kind == "ymd":
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        elif kind == "mdy4":
            mo, d, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        else:
            mo, d, y2 = int(m.group(1)), int(m.group(2)), int(m.group(3))
            y = 2000 + y2 if y2 < 70 else 1900 + y2
        try:
            return datetime(y, mo, d).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def format_comparison_date(iso_date: str, style_profile: StyleProfile) -> str:
    """Format canonical YYYY-MM-DD according to radiologist's StyleProfile."""
    try:
        dt = datetime.strptime(iso_date, "%Y-%m-%d")
    except ValueError:
        return iso_date
    if style_profile.comparison_date_format == "YYYY-MM-DD":
        return dt.strftime("%Y-%m-%d")
    if style_profile.comparison_date_format == "Month DD, YYYY":
        return dt.strftime("%B %d, %Y").replace(" 0", " ")
    return dt.strftime("%m/%d/%Y")


def merge_pacs_prior_headers(
    *,
    existing: list[PriorComparisonEntry],
    incoming_headers: list[dict[str, str]],
    current_study_date: Optional[str],
    current_exam_name: Optional[str],
    primary_patient_hash: Optional[str],
    style_profile: StyleProfile,
) -> tuple[list[PriorComparisonEntry], Optional[str], int]:
    """Merge PACS viewport header scans into verbatim COMPARISON entries.

    - Uses exact PACS exam_name verbatim.
    - Never auto-excludes prior or same-day companion exams.
    - Blocks any viewport whose local patient_hash differs from Monitor 1's primary_patient_hash.
    """
    cur_iso = parse_date_to_iso(current_study_date or "") if current_study_date else None
    cur_exam_norm = (current_exam_name or "").strip().upper()
    cross_patient_warning: Optional[str] = None

    by_key: dict[tuple[str, str], PriorComparisonEntry] = {}
    for entry in existing:
        iso = parse_date_to_iso(entry.date_of_service) or entry.date_of_service
        by_key[(entry.exam_name.strip().upper(), iso)] = entry

    added_count = 0
    for hdr in incoming_headers:
        raw_exam = (hdr.get("exam_name") or "").strip()
        raw_date = (hdr.get("date_of_service") or "").strip()
        monitor_id = hdr.get("monitor_id") or "monitor_2"
        vp_hash = (hdr.get("patient_hash") or "").strip() or None

        if not raw_exam or not raw_date:
            continue

        # Cross-patient safety guard (strictly local one-way hash; zero PHI transmitted)
        if primary_patient_hash and vp_hash and vp_hash != primary_patient_hash:
            cross_patient_warning = (
                f"Different patient detected on {monitor_id} (header '{raw_exam}' {raw_date}) — "
                "prior comparison skipped for patient safety."
            )
            continue

        hdr_iso = parse_date_to_iso(raw_date)
        if not hdr_iso:
            continue

        # Skip only future dates or exact duplicate of the active current exam on the exact same date
        if cur_iso and hdr_iso > cur_iso:
            continue
        if cur_iso and hdr_iso == cur_iso and cur_exam_norm and raw_exam.upper() == cur_exam_norm:
            continue

        dedup_key = (raw_exam.upper(), hdr_iso)
        if dedup_key in by_key:
            continue

        formatted_date = format_comparison_date(hdr_iso, style_profile)
        by_key[dedup_key] = PriorComparisonEntry(
            exam_name=raw_exam,  # Exact verbatim PACS exam name preserved!
            date_of_service=formatted_date,
            modality=hdr.get("modality") or None,
            monitor_id=monitor_id,
            source="pacs_hud",
            included=True,
        )
        added_count += 1

    # Sort most recent prior first
    merged = sorted(
        by_key.values(),
        key=lambda e: parse_date_to_iso(e.date_of_service) or e.date_of_service,
        reverse=True,
    )
    return merged, cross_patient_warning, added_count
