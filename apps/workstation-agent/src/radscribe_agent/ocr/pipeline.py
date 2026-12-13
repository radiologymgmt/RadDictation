"""2x Lanczos upscaling + RapidOCR pipeline + HUD regex & centroid laterality parser."""

from __future__ import annotations

import re
import time
from typing import Optional, Protocol

import numpy as np
from PIL import Image
from radscribe_schemas import (
    CalibrationProfile,
    EstimatedSide,
    HudMetadata,
    HudRegexRules,
    MarkingEvent,
    MarkingEventType,
    MeasurementUnit,
    MeasurementValue,
    OrientationTags,
    QuadrantId,
    StudyContext,
)

from ..calibration.profile import crop_viewport_with_phi_mask, get_monitor_calibration, rect_to_pixels
from .delta_isolation import classify_primitive_geometry, isolate_annotation_delta

_BIDIR_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*(mm|cm)\b", re.IGNORECASE)
_LINEAR_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(mm2|cm2|mm|cm|HU)\b", re.IGNORECASE)
_HU_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*HU\b", re.IGNORECASE)


class OCREngine(Protocol):
    def extract_text(self, crop_rgb: np.ndarray) -> tuple[str, float]:
        """Return (text, mean_confidence)."""
        ...


def upscale_2x_lanczos(crop_rgb: np.ndarray, trim_threshold: int = 40) -> np.ndarray:
    """Tightly trim empty black margins, then upscale ROI 2.0x via Lanczos to preserve decimal points."""
    gray_max = crop_rgb.max(axis=2)
    ys, xs = np.nonzero(gray_max > trim_threshold)
    if len(ys) > 0:
        h, w = crop_rgb.shape[:2]
        y1, y2 = max(0, int(ys.min()) - 4), min(h, int(ys.max()) + 5)
        x1, x2 = max(0, int(xs.min()) - 4), min(w, int(xs.max()) + 5)
        crop_rgb = crop_rgb[y1:y2, x1:x2]

    try:
        import cv2  # type: ignore

        h, w = crop_rgb.shape[:2]
        return cv2.resize(crop_rgb, (w * 2, h * 2), interpolation=cv2.INTER_LANCZOS4)
    except ImportError:
        img = Image.fromarray(crop_rgb)
        upscaled = img.resize((img.width * 2, img.height * 2), resample=Image.Resampling.LANCZOS)
        return np.asarray(upscaled, dtype=np.uint8)


class RapidOCREngine:
    """Local ONNX RapidOCR engine (zero network calls, <80ms on cropped ROIs)."""

    def __init__(self) -> None:
        from rapidocr_onnxruntime import RapidOCR  # type: ignore

        self._engine = RapidOCR()

    def extract_text(self, crop_rgb: np.ndarray) -> tuple[str, float]:
        result, _ = self._engine(crop_rgb)
        if not result:
            return "", 0.0
        texts = [str(item[1]).strip() for item in result if len(item) >= 3]
        scores = [float(item[2]) for item in result if len(item) >= 3]
        return " ".join(texts).strip(), (sum(scores) / len(scores) if scores else 0.0)


class PixelTemplateOCREngine:
    """Fast vectorized glyph-matching OCR fallback for headless CI golden-image benchmarks.

    Matches rendered PACS overlay glyphs directly from 2x Lanczos upscaled RGB pixels
    using baseline-aligned grayscale templates and a single vectorized NumPy dot product.
    """

    BOX_H = 38
    BOX_W = 28

    def __init__(self, font_size: int = 16) -> None:
        from PIL import ImageDraw, ImageFont

        self._font = ImageFont.load_default(size=font_size)
        chars = "0123456789.:-/x×ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
        labels: list[str] = []
        vectors: list[np.ndarray] = []
        seen: set[str] = set()

        ref_canvas = Image.new("L", (40, 40), 0)
        ImageDraw.Draw(ref_canvas).text((6, 6), "H", fill=255, font=self._font)
        ref_arr = np.asarray(ref_canvas.resize((80, 80), resample=Image.Resampling.LANCZOS), dtype=np.uint8)
        ref_ys = np.nonzero(ref_arr > 115)[0]
        ref_top = int(ref_ys.min()) if len(ref_ys) > 0 else 12

        for ch in chars:
            if ch in seen:
                continue
            seen.add(ch)
            canvas = Image.new("L", (40, 40), 0)
            ImageDraw.Draw(canvas).text((6, 6), ch, fill=255, font=self._font)
            arr2 = np.asarray(canvas.resize((80, 80), resample=Image.Resampling.LANCZOS), dtype=np.uint8)
            xs = np.nonzero(arr2 > 115)[1]
            if len(xs) == 0:
                continue
            band_slice = arr2[ref_top : ref_top + self.BOX_H, xs.min() : xs.max() + 1]
            labels.append(ch)
            vectors.append(self._pack_aligned(band_slice))

        self._labels = labels
        self._matrix = np.stack(vectors, axis=0)

    @classmethod
    def _pack_aligned(cls, gray_patch: np.ndarray) -> np.ndarray:
        """Align grayscale glyph slice horizontally centered while preserving vertical baseline."""
        h, w = gray_patch.shape
        out = np.zeros((cls.BOX_H, cls.BOX_W), dtype=np.float32)
        if h > cls.BOX_H or w > cls.BOX_W:
            scale = min(cls.BOX_H / h, cls.BOX_W / w)
            nh, nw = max(1, int(round(h * scale))), max(1, int(round(w * scale)))
            resized = Image.fromarray(gray_patch).resize((nw, nh), resample=Image.Resampling.BILINEAR)
            patch = np.asarray(resized, dtype=np.float32) / 255.0
        else:
            patch = gray_patch.astype(np.float32) / 255.0
            nh, nw = h, w
        x0 = (cls.BOX_W - nw) // 2
        out[0:nh, x0 : x0 + nw] = patch
        vec = (out * 2.0 - 1.0).ravel()
        norm = float(np.linalg.norm(vec))
        return vec / norm if norm > 1e-6 else vec

    def _match_char(self, band_gray: np.ndarray) -> tuple[str, float]:
        mask = band_gray > 115
        ys, xs = np.nonzero(mask)
        if len(ys) == 0:
            return "", 0.0
        gh = int(ys.max() - ys.min() + 1)
        gw = int(xs.max() - xs.min() + 1)
        # Filter out long horizontal caliper bars (not text glyphs)
        if gw > 30 and gh <= 10:
            return "", 0.0
        vec = self._pack_aligned(band_gray[:, xs.min() : xs.max() + 1])
        scores = self._matrix @ vec
        best_idx = int(np.argmax(scores))
        best_score = float(scores[best_idx])
        if best_score < 0.55:
            return "", 0.0
        return self._labels[best_idx], max(0.0, min(1.0, best_score))

    def extract_text(self, crop_rgb: np.ndarray) -> tuple[str, float]:
        gray = crop_rgb.max(axis=2)
        mask = gray > 115
        if int(mask.sum()) < 8:
            return "", 0.0

        row_has = mask.any(axis=1)
        lines: list[tuple[int, int]] = []
        in_seg, start = False, 0
        for y, flag in enumerate(row_has):
            if flag and not in_seg:
                in_seg, start = True, y
            elif not flag and in_seg:
                if y - start >= 6:
                    lines.append((start, y))
                in_seg = False
        if in_seg and len(row_has) - start >= 6:
            lines.append((start, len(row_has)))

        line_texts: list[str] = []
        scores: list[float] = []
        for y1, y2 in lines:
            band_gray = gray[y1:y2, :]
            band_mask = mask[y1:y2, :]
            col_has = band_mask.any(axis=0)
            chars: list[str] = []
            c_in, c_start, prev_end = False, 0, None
            for x, flag in enumerate(col_has):
                if flag and not c_in:
                    if prev_end is not None and (x - prev_end) >= 12:
                        chars.append(" ")
                    c_in, c_start = True, x
                elif not flag and c_in:
                    ch, sc = self._match_char(band_gray[:, c_start:x])
                    if ch:
                        chars.append(ch)
                        scores.append(sc)
                    prev_end = x
                    c_in = False
            if c_in:
                ch, sc = self._match_char(band_gray[:, c_start:])
                if ch:
                    chars.append(ch)
                    scores.append(sc)
            line_texts.append("".join(chars).strip())

        full_text = " ".join(t for t in line_texts if t).strip()
        mean_conf = sum(scores) / len(scores) if scores else 0.0
        return full_text, round(mean_conf, 3)


def create_default_ocr_engine() -> OCREngine:
    try:
        return RapidOCREngine()
    except Exception:
        return PixelTemplateOCREngine()


def parse_measurement_ocr(raw_text: str, confidence: float) -> Optional[MeasurementValue]:
    text = raw_text.strip()
    if not text:
        return None
    hu_m = _HU_RE.search(text)
    mean_hu = float(hu_m.group(1)) if hu_m else None

    bidir = _BIDIR_RE.search(text)
    if bidir:
        v1, v2, unit_raw = float(bidir.group(1)), float(bidir.group(2)), bidir.group(3).lower()
        mult = 10.0 if unit_raw == "cm" else 1.0
        mm1, mm2 = round(v1 * mult, 4), round(v2 * mult, 4)
        long_mm, short_mm = (mm1, mm2) if mm1 >= mm2 else (mm2, mm1)
        return MeasurementValue(
            raw_text=text,
            display_value=max(v1, v2),
            display_unit=MeasurementUnit.CM if unit_raw == "cm" else MeasurementUnit.MM,
            canonical_mm=long_mm,
            long_axis_mm=long_mm,
            short_axis_mm=short_mm,
            mean_diameter_mm=round((long_mm + short_mm) / 2.0, 4),
            mean_hu=mean_hu,
            confidence=confidence,
        )

    lin = _LINEAR_RE.search(text)
    if lin:
        val, u_raw = float(lin.group(1)), lin.group(2).lower()
        if u_raw == "mm":
            return MeasurementValue(
                raw_text=text,
                display_value=val,
                display_unit=MeasurementUnit.MM,
                canonical_mm=round(val, 4),
                mean_hu=mean_hu,
                confidence=confidence,
            )
        if u_raw == "cm":
            return MeasurementValue(
                raw_text=text,
                display_value=val,
                display_unit=MeasurementUnit.CM,
                canonical_mm=round(val * 10.0, 4),
                mean_hu=mean_hu,
                confidence=confidence,
            )
        if u_raw == "hu":
            return MeasurementValue(
                raw_text=text,
                display_value=val,
                display_unit=MeasurementUnit.HU,
                mean_hu=val,
                confidence=confidence,
            )
    return None


def estimate_side_from_centroid(
    centroid_x: Optional[float],
    orientation: OrientationTags,
    midline_margin: float = 0.08,
) -> EstimatedSide:
    if centroid_x is None:
        return EstimatedSide.UNKNOWN
    if abs(centroid_x - 0.5) <= midline_margin:
        return EstimatedSide.MIDLINE
    lt = (orientation.left_edge or "").upper()
    rt = (orientation.right_edge or "").upper()
    if {lt, rt} != {"R", "L"}:
        return EstimatedSide.UNKNOWN
    if centroid_x < 0.5:
        return EstimatedSide.RIGHT if lt == "R" else EstimatedSide.LEFT
    return EstimatedSide.LEFT if rt == "L" else EstimatedSide.RIGHT


class MarkingCapturePipeline:
    """End-to-end local (<150ms) frame-pair -> isolated marking -> OCR -> MarkingEvent pipeline."""

    def __init__(
        self,
        profile: CalibrationProfile,
        ocr_engine: Optional[OCREngine] = None,
        hud_regex: Optional[HudRegexRules] = None,
        current_study_date: Optional[str] = None,
    ) -> None:
        self._profile = profile
        self._ocr = ocr_engine or create_default_ocr_engine()
        self._regex = hud_regex or HudRegexRules()
        self._current_study_date = current_study_date

    def process_frame_pair(
        self,
        *,
        before_frame_rgb: np.ndarray,
        after_frame_rgb: np.ndarray,
        quadrant_id: QuadrantId,
        session_id: str,
        workstation_id: str,
        sequence_num: int,
        monitor_id: Optional[str] = None,
        display_label: Optional[str] = None,
    ) -> Optional[MarkingEvent]:
        t0 = time.perf_counter()

        before_tile, vp = crop_viewport_with_phi_mask(
            before_frame_rgb, self._profile, quadrant_id, monitor_id=monitor_id
        )
        after_tile, _ = crop_viewport_with_phi_mask(
            after_frame_rgb, self._profile, quadrant_id, monitor_id=monitor_id
        )
        mon_cal = get_monitor_calibration(self._profile, monitor_id)

        iso = isolate_annotation_delta(before_tile, after_tile)
        if not iso.accepted or iso.bbox_pixels is None:
            return None

        th, tw = after_tile.shape[:2]

        # 1. OCR the isolated annotation bbox (2x Lanczos upscaled)
        ax1, ay1, ax2, ay2 = iso.bbox_pixels
        ann_crop = upscale_2x_lanczos(after_tile[ay1:ay2, ax1:ax2])
        ann_text, ann_conf = self._ocr.extract_text(ann_crop)

        # 2. OCR tile-relative HUD Series/Image & Study Date (2x Lanczos upscaled)
        sx1, sy1, sx2, sy2 = rect_to_pixels(vp.hud_series_image_rect, tw, th)
        se_im_text, _ = self._ocr.extract_text(upscale_2x_lanczos(after_tile[sy1:sy2, sx1:sx2]))

        dx1, dy1, dx2, dy2 = rect_to_pixels(vp.hud_study_date_rect, tw, th)
        date_text, _ = self._ocr.extract_text(upscale_2x_lanczos(after_tile[dy1:dy2, dx1:dx2]))

        # 3. Orientation tags (viewer-left and viewer-right edges)
        left_tag: Optional[str] = None
        right_tag: Optional[str] = None
        if vp.hud_orientation_left_rect:
            lx1, ly1, lx2, ly2 = rect_to_pixels(vp.hud_orientation_left_rect, tw, th)
            lt_raw, _ = self._ocr.extract_text(upscale_2x_lanczos(after_tile[ly1:ly2, lx1:lx2]))
            m_l = re.search(self._regex.orientation, lt_raw.upper())
            left_tag = m_l.group(1) if m_l else None
        if vp.hud_orientation_right_rect:
            rx1, ry1, rx2, ry2 = rect_to_pixels(vp.hud_orientation_right_rect, tw, th)
            rt_raw, _ = self._ocr.extract_text(upscale_2x_lanczos(after_tile[ry1:ry2, rx1:rx2]))
            m_r = re.search(self._regex.orientation, rt_raw.upper())
            right_tag = m_r.group(1) if m_r else None

        se_match = re.search(self._regex.series, se_im_text, re.IGNORECASE)
        im_match = re.search(self._regex.image, se_im_text, re.IGNORECASE)
        dt_match = re.search(self._regex.study_date, date_text)

        study_date = dt_match.group(1).replace("/", "-") if dt_match else None
        study_context = StudyContext.UNKNOWN
        if "PRIOR" in date_text.upper():
            study_context = StudyContext.PRIOR
        elif "CURRENT" in date_text.upper():
            study_context = StudyContext.CURRENT
        elif study_date and self._current_study_date:
            study_context = StudyContext.CURRENT if study_date == self._current_study_date else StudyContext.PRIOR
        elif mon_cal is not None and mon_cal.study_context_hint != StudyContext.UNKNOWN:
            study_context = mon_cal.study_context_hint

        orientation = OrientationTags(left_edge=left_tag, right_edge=right_tag)
        measurement = parse_measurement_ocr(ann_text, ann_conf)
        primitive = classify_primitive_geometry(
            np.ones((th, tw), dtype=bool),
            iso.bbox_pixels,
            ocr_text=ann_text,
        )
        estimated_side = estimate_side_from_centroid(
            centroid_x=iso.centroid_normalized.x if iso.centroid_normalized else None,
            orientation=orientation,
        )

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return MarkingEvent(
            event_type=MarkingEventType.CREATED,
            session_id=session_id,
            workstation_id=workstation_id,
            sequence_num=sequence_num,
            monitor_id=monitor_id,
            display_label=display_label or (mon_cal.label if mon_cal is not None else None),
            quadrant=quadrant_id,
            primitive_type=primitive,
            measurement=measurement,
            user_label=ann_text if measurement is None and ann_text else None,
            hud=HudMetadata(
                series_number=int(se_match.group(1)) if se_match else None,
                image_number=int(im_match.group(1)) if im_match else None,
                study_date=study_date,
                study_context=study_context,
                orientation_tags=orientation,
            ),
            bbox_normalized=iso.bbox_normalized,
            centroid_normalized=iso.centroid_normalized,
            estimated_side=estimated_side,
            ocr_latency_ms=elapsed_ms,
        )
