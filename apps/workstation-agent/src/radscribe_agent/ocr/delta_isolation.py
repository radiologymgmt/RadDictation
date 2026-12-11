"""HSV overlay-assisted delta frame isolation & geometric primitive classification.

Why HSV + connected components beats raw global pixel-change %:
- Diagnostic CT slices are grayscale (saturation ~ 0), whereas PACS calipers, arrows,
  and labels are typically high-contrast colored/bright overlays.
- A thin 1px caliper on a 4K/5MP quadrant can change <0.04% of total pixels (raw % drops it),
  while slice scrolling or window/level changes shift grayscale pixels across >15% of the tile.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
from radscribe_schemas import NormalizedPoint, NormalizedRect, PrimitiveType


@dataclass(frozen=True)
class DeltaIsolationResult:
    accepted: bool
    reason: str
    changed_ratio: float
    overlay_pixel_count: int
    bbox_pixels: Optional[tuple[int, int, int, int]] = None  # (x1, y1, x2, y2)
    bbox_normalized: Optional[NormalizedRect] = None
    centroid_normalized: Optional[NormalizedPoint] = None
    primitive_type: PrimitiveType = PrimitiveType.LINEAR_CALIPER


def _rgb_overlay_mask(rgb: np.ndarray, sat_threshold: float = 0.25, val_threshold: int = 120) -> np.ndarray:
    """Fast integer HSV-equivalent mask detecting colored PACS overlays on grayscale CT."""
    r = rgb[:, :, 0]
    g = rgb[:, :, 1]
    b = rgb[:, :, 2]
    cmax = np.maximum(np.maximum(r, g), b).astype(np.uint16)
    cmin = np.minimum(np.minimum(r, g), b).astype(np.uint16)
    delta = cmax - cmin
    # Equivalent to delta / cmax >= sat_threshold without float32 conversion
    sat_num = int(round(sat_threshold * 100))
    return (delta * 100 >= cmax * sat_num) & (cmax >= val_threshold)


def classify_primitive_geometry(
    overlay_diff_mask: np.ndarray,
    bbox_px: tuple[int, int, int, int],
    ocr_text: str = "",
) -> PrimitiveType:
    """Classify drawn PACS primitive using overlay geometry and parsed label syntax."""
    x1, y1, x2, y2 = bbox_px
    bw = max(1, x2 - x1)
    bh = max(1, y2 - y1)
    aspect = max(bw, bh) / max(1.0, min(bw, bh))
    sub = overlay_diff_mask[y1:y2, x1:x2]
    fill_ratio = float(sub.sum()) / float(bw * bh)

    lower_txt = ocr_text.lower()
    if "x" in lower_txt or "×" in lower_txt:
        return PrimitiveType.BIDIRECTIONAL_CALIPER
    if "hu" in lower_txt or "mm2" in lower_txt or "cm2" in lower_txt:
        return PrimitiveType.ROI_POLYGON_OR_ELLIPSE
    if any(u in lower_txt for u in ("mm", "cm")):
        return PrimitiveType.LINEAR_CALIPER
    if aspect < 1.8 and 0.04 < fill_ratio < 0.35 and bw >= 24 and bh >= 24:
        return PrimitiveType.ROI_POLYGON_OR_ELLIPSE
    if ocr_text.strip() and not any(ch.isdigit() for ch in ocr_text):
        return PrimitiveType.TEXT_CALLOUT
    return PrimitiveType.ARROW_POINTER


def isolate_annotation_delta(
    before_tile_rgb: np.ndarray,
    after_tile_rgb: np.ndarray,
    *,
    max_global_change_ratio: float = 0.15,
    min_overlay_pixels: int = 18,
    min_grayscale_diff_pixels: int = 40,
) -> DeltaIsolationResult:
    """Isolate newly drawn PACS annotations between before/after viewport tiles."""
    if before_tile_rgb.shape != after_tile_rgb.shape:
        return DeltaIsolationResult(False, "shape_mismatch", 1.0, 0)

    h, w = before_tile_rgb.shape[:2]
    total_pixels = max(1, h * w)

    # 1. Fast uint8 channel diff (rejects slice scrolling & Window/Level drag without int16 copies)
    a0, a1, a2 = after_tile_rgb[:, :, 0], after_tile_rgb[:, :, 1], after_tile_rgb[:, :, 2]
    b0, b1, b2 = before_tile_rgb[:, :, 0], before_tile_rgb[:, :, 1], before_tile_rgb[:, :, 2]
    changed_mask = (
        ((np.maximum(a0, b0) - np.minimum(a0, b0)) > 18)
        | ((np.maximum(a1, b1) - np.minimum(a1, b1)) > 18)
        | ((np.maximum(a2, b2) - np.minimum(a2, b2)) > 18)
    )
    changed_count = int(changed_mask.sum())
    changed_ratio = changed_count / total_pixels

    if changed_ratio > max_global_change_ratio:
        return DeltaIsolationResult(
            accepted=False,
            reason="rejected_scroll_or_window_level",
            changed_ratio=changed_ratio,
            overlay_pixel_count=0,
        )

    if changed_count < min_overlay_pixels:
        return DeltaIsolationResult(
            accepted=False,
            reason="rejected_empty_click_or_noise",
            changed_ratio=changed_ratio,
            overlay_pixel_count=0,
        )

    # 2. Evaluate HSV saturation ONLY on changed pixels (100x fewer pixels than full tile!)
    ys_c, xs_c = np.nonzero(changed_mask)
    aft_px = after_tile_rgb[ys_c, xs_c]
    bef_px = before_tile_rgb[ys_c, xs_c]

    def _px_is_overlay(px: np.ndarray) -> np.ndarray:
        cmax = px.max(axis=1).astype(np.uint16)
        cmin = px.min(axis=1).astype(np.uint16)
        return ((cmax - cmin) * 100 >= cmax * 25) & (cmax >= 120)

    is_new_overlay = _px_is_overlay(aft_px) & (~_px_is_overlay(bef_px))
    overlay_count = int(is_new_overlay.sum())

    if overlay_count >= min_overlay_pixels:
        sel_ys, sel_xs = ys_c[is_new_overlay], xs_c[is_new_overlay]
    else:
        # Fallback for monochrome bright white PACS overlays on dark CT
        is_bright = (aft_px.min(axis=1) >= 215) & (bef_px.max(axis=1) < 180)
        bright_count = int(is_bright.sum())
        if bright_count < min_grayscale_diff_pixels:
            return DeltaIsolationResult(
                accepted=False,
                reason="rejected_empty_click_or_noise",
                changed_ratio=changed_ratio,
                overlay_pixel_count=overlay_count,
            )
        sel_ys, sel_xs = ys_c[is_bright], xs_c[is_bright]
        overlay_count = bright_count

    # 3. Extract tight bounding box & reject full-tile popup/context menu noise
    x1, x2 = int(sel_xs.min()), int(sel_xs.max()) + 1
    y1, y2 = int(sel_ys.min()), int(sel_ys.max()) + 1
    bbox_area_ratio = ((x2 - x1) * (y2 - y1)) / total_pixels
    if bbox_area_ratio > 0.45:
        return DeltaIsolationResult(
            accepted=False,
            reason="rejected_large_ui_popup",
            changed_ratio=changed_ratio,
            overlay_pixel_count=overlay_count,
        )

    pad = 8
    px1 = max(0, x1 - pad)
    py1 = max(0, y1 - pad)
    px2 = min(w, x2 + pad)
    py2 = min(h, y2 + pad)

    cx = float(sel_xs.mean()) / float(w)
    cy = float(sel_ys.mean()) / float(h)

    active_mask = np.zeros((h, w), dtype=bool)
    active_mask[sel_ys, sel_xs] = True

    return DeltaIsolationResult(
        accepted=True,
        reason="annotation_isolated",
        changed_ratio=changed_ratio,
        overlay_pixel_count=overlay_count,
        bbox_pixels=(px1, py1, px2, py2),
        bbox_normalized=NormalizedRect(
            x=round(px1 / w, 4),
            y=round(py1 / h, 4),
            width=round(max(1, px2 - px1) / w, 4),
            height=round(max(1, py2 - py1) / h, 4),
        ),
        centroid_normalized=NormalizedPoint(x=round(cx, 4), y=round(cy, 4)),
        primitive_type=classify_primitive_geometry(active_mask, (px1, py1, px2, py2)),
    )


def detect_removed_marking_id(
    after_undo_tile_rgb: np.ndarray,
    active_markings_bboxes: dict[str, NormalizedRect],
) -> Optional[str]:
    """Post-keystroke undo reconciliation: verify which cached marking's overlay actually disappeared."""
    h, w = after_undo_tile_rgb.shape[:2]
    overlay = _rgb_overlay_mask(after_undo_tile_rgb) | (after_undo_tile_rgb.min(axis=2) >= 215)

    for marking_id, norm_rect in reversed(list(active_markings_bboxes.items())):
        x1 = max(0, int(norm_rect.x * w))
        y1 = max(0, int(norm_rect.y * h))
        x2 = min(w, int((norm_rect.x + norm_rect.width) * w))
        y2 = min(h, int((norm_rect.y + norm_rect.height) * h))
        region = overlay[y1:y2, x1:x2]
        if int(region.sum()) < 10:
            return marking_id
    return None
