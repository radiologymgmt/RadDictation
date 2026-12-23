"""Tests for Zero-PHI GE LOGIQ E10 table watcher & PACS Prior HUD header scanner."""

from __future__ import annotations

import numpy as np

from radscribe_agent.ocr.us_table_watcher import (
    GELogiqTableWatcher,
    compute_local_patient_hash,
    mask_ge_logiq_phi_banners,
    parse_prior_hud_strip_text,
)


class _StubOCR:
    def __init__(self, text: str) -> None:
        self._text = text

    def extract_text(self, crop_rgb: np.ndarray) -> tuple[str, float]:
        # Verify top-center GE PHI banner was blacked out before OCR
        h, w = crop_rgb.shape[:2]
        assert int(crop_rgb[int(h * 0.05), int(w * 0.45)].sum()) == 0
        return self._text, 0.99


def test_mask_ge_logiq_phi_banners_and_dedup() -> None:
    frame = np.full((720, 1280, 3), 255, dtype=np.uint8)
    masked = mask_ge_logiq_phi_banners(frame)
    assert int(masked[30, 560].sum()) == 0  # Top-center GE banner blacked out
    assert int(masked[60, 1150].sum()) == 0  # Top-right PACS block blacked out
    assert int(masked[360, 400].sum()) == 765  # Measurement table area preserved

    watcher = GELogiqTableWatcher(ocr_engine=_StubOCR("B Mode Measurements\nPage 1/2\nAo Prox AP 1.98 cm"))
    first = watcher.inspect_viewport_frame(frame)
    assert first is not None
    assert first.page_number == 1
    assert first.total_pages == 2
    # Duplicate scan of identical page returns None
    assert watcher.inspect_viewport_frame(frame) is None


def test_prior_hud_strip_verbatim_exam_name_and_local_patient_hash() -> None:
    hdr = parse_prior_hud_strip_text(
        hud_text="US ABD COMPLETE\n09/18/2025\nSe1 Im1000",
        monitor_id="monitor_2",
        patient_strip_text="MRN-6923115",
    )
    assert hdr is not None
    assert hdr.exam_name == "US ABD COMPLETE"
    assert hdr.date_of_service == "09/18/2025"
    assert hdr.patient_hash == compute_local_patient_hash("MRN-6923115")
    assert hdr.patient_hash != compute_local_patient_hash("MRN-9999999")
