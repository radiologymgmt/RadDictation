"""Zero-PHI local GE LOGIQ E10 Ultrasound table watcher & PACS Prior HUD header scanner.

Strictly Non-SaMD:
- Masks Patient Name / MRN / DOB banners locally in RAM before running OCR.
- Computes a one-way salted SHA-256 hash of the masked patient strip locally to detect cross-patient
  mismatches between Monitor 1 and Monitor 2 without ever transmitting PHI off the workstation.
- Emits only de-identified GE LOGIQ E10 table text rows and verbatim (Exam Name, Date of Service) pairs.
"""

from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass
from typing import Optional

import numpy as np

from .pipeline import OCREngine, RapidOCREngine

_DATE_RE = re.compile(r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}[/-]\d{1,2}[/-]\d{1,2})\b")
_PAGE_RE = re.compile(r"\bPage\s+(\d+)\s*/\s*(\d+)\b", re.IGNORECASE)
_GE_HEADER_RE = re.compile(r"(B\s*Mode\s*Measurements|Doppler\s*Measurements|OB\s*Measurements|LOGIQE10|Parameter\s+Value)", re.IGNORECASE)


@dataclass(frozen=True)
class CapturedUSTable:
    raw_table_text: str
    page_number: int
    total_pages: int
    ocr_latency_ms: float
    page_fingerprint: str


@dataclass(frozen=True)
class CapturedPriorHudHeader:
    exam_name: str
    date_of_service: str
    monitor_id: str
    patient_hash: Optional[str]
    ocr_latency_ms: float


def mask_ge_logiq_phi_banners(frame_rgb: np.ndarray) -> np.ndarray:
    """Black out top-center and top-right GE LOGIQ E10 / PACS patient-name PHI regions in local RAM."""
    masked = frame_rgb.copy()
    h, w = masked.shape[:2]
    # Top-center GE patient banner (x: 38%..58%, y: 0..11%)
    masked[0 : int(h * 0.11), int(w * 0.38) : int(w * 0.58)] = 0
    # Top-right PACS patient demographic block (x: 80%..100%, y: 5%..18%)
    masked[int(h * 0.05) : int(h * 0.18), int(w * 0.80) : w] = 0
    return masked


def compute_local_patient_hash(patient_strip_text: str, session_salt: str = "radscribe_local_salt") -> Optional[str]:
    """Compute one-way local SHA-256 hash of patient ID/name strip (never leaves workstation in plaintext)."""
    norm = re.sub(r"[^A-Z0-9]", "", patient_strip_text.upper())
    if len(norm) < 3:
        return None
    return hashlib.sha256(f"{session_salt}:{norm}".encode("utf-8")).hexdigest()[:16]


class GELogiqTableWatcher:
    """Watches configured PACS viewport for GE LOGIQ E10 measurement summary tables (Page 1/2, Page 2/2)."""

    def __init__(self, ocr_engine: Optional[OCREngine] = None) -> None:
        self._ocr: Optional[OCREngine] = ocr_engine
        self._seen_fingerprints: set[str] = set()

    def _get_ocr(self) -> OCREngine:
        if self._ocr is None:
            self._ocr = RapidOCREngine()
        return self._ocr

    def reset_for_new_study(self) -> None:
        self._seen_fingerprints.clear()

    def inspect_viewport_frame(self, viewport_rgb: np.ndarray) -> Optional[CapturedUSTable]:
        """Mask PHI locally, extract GE LOGIQ E10 table rows, and deduplicate by page fingerprint."""
        t0 = time.perf_counter()
        masked = mask_ge_logiq_phi_banners(viewport_rgb)
        text, _ = self._get_ocr().extract_text(masked)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        if not text or not _GE_HEADER_RE.search(text):
            return None

        page_num, total_pages = 1, 1
        m_page = _PAGE_RE.search(text)
        if m_page:
            page_num = int(m_page.group(1))
            total_pages = int(m_page.group(2))

        fp = hashlib.sha256(f"p{page_num}/{total_pages}:{text.strip()}".encode("utf-8")).hexdigest()[:16]
        if fp in self._seen_fingerprints:
            return None
        self._seen_fingerprints.add(fp)
        return CapturedUSTable(
            raw_table_text=text,
            page_number=page_num,
            total_pages=total_pages,
            ocr_latency_ms=elapsed_ms,
            page_fingerprint=fp,
        )


def parse_prior_hud_strip_text(
    *,
    hud_text: str,
    monitor_id: str,
    patient_strip_text: str = "",
    ocr_latency_ms: float = 0.0,
) -> Optional[CapturedPriorHudHeader]:
    """Extract exact verbatim PACS Exam Name + Date of Service from a corner HUD text strip."""
    m_date = _DATE_RE.search(hud_text)
    if not m_date:
        return None
    dos = m_date.group(1)

    # Extract exact study/exam description line (stripping date, Se/Im, WC/WW, Zoom lines)
    exam_name = ""
    for raw_line in hud_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if _DATE_RE.search(line) and len(line) <= 24:
            continue
        if re.match(r"^(?:Se\s*\d+|Im\s*\d+|SL:|SP:|WC:|WW:|Zoom:|Id|LOGIQ)", line, re.IGNORECASE):
            continue
        # Remove trailing date if exam name and date share a line
        cleaned = _DATE_RE.sub("", line).strip(" -|·:")
        if len(cleaned) >= 3:
            exam_name = cleaned
            break

    if not exam_name:
        return None

    return CapturedPriorHudHeader(
        exam_name=exam_name,
        date_of_service=dos,
        monitor_id=monitor_id,
        patient_hash=compute_local_patient_hash(patient_strip_text) if patient_strip_text else None,
        ocr_latency_ms=ocr_latency_ms,
    )
