"""Window-relative normalized (0.0-1.0) DPI-aware calibration mapper & Zero-PHI masker."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np
from radscribe_schemas import CalibrationProfile, NormalizedRect, QuadrantId, ViewportCalibration


def load_calibration_profile(path: str | Path) -> CalibrationProfile:
    return CalibrationProfile.model_validate_json(Path(path).read_text(encoding="utf-8"))


def rect_to_pixels(rect: NormalizedRect, width: int, height: int) -> tuple[int, int, int, int]:
    """Convert normalized (0.0-1.0) rect into clamped pixel bounds (x1, y1, x2, y2)."""
    x1 = max(0, min(width - 1, int(round(rect.x * width))))
    y1 = max(0, min(height - 1, int(round(rect.y * height))))
    x2 = max(x1 + 1, min(width, int(round((rect.x + rect.width) * width))))
    y2 = max(y1 + 1, min(height, int(round((rect.y + rect.height) * height))))
    return x1, y1, x2, y2


def resolve_quadrant(
    profile: CalibrationProfile,
    norm_x: float,
    norm_y: float,
) -> Optional[ViewportCalibration]:
    """Map window-relative click coordinate (0.0-1.0) to its calibrated viewport tile."""
    for vp in profile.viewports:
        r = vp.viewport_rect
        if r.x <= norm_x <= (r.x + r.width) and r.y <= norm_y <= (r.y + r.height):
            return vp
    return None


def crop_viewport_with_phi_mask(
    frame_rgb: np.ndarray,
    profile: CalibrationProfile,
    quadrant_id: QuadrantId,
) -> tuple[np.ndarray, ViewportCalibration]:
    """Crop the active viewport tile first (fast), then black-out all PHI redaction zones before OCR."""
    vp = next((v for v in profile.viewports if v.quadrant_id == quadrant_id), None)
    if vp is None:
        raise KeyError(f"Quadrant '{quadrant_id}' not present in profile '{profile.profile_id}'")

    h, w = frame_rgb.shape[:2]
    vx1, vy1, vx2, vy2 = rect_to_pixels(vp.viewport_rect, w, h)
    tile = frame_rgb[vy1:vy2, vx1:vx2].copy()
    th, tw = tile.shape[:2]

    # Apply any overlapping global PHI banner redactions in tile coordinates
    for g_rect in profile.global_phi_redaction_rects:
        gx1, gy1, gx2, gy2 = rect_to_pixels(g_rect, w, h)
        ix1, iy1 = max(0, gx1 - vx1), max(0, gy1 - vy1)
        ix2, iy2 = min(tw, gx2 - vx1), min(th, gy2 - vy1)
        if ix2 > ix1 and iy2 > iy1:
            tile[iy1:iy2, ix1:ix2] = 0

    for p_rect in vp.phi_redaction_rects:
        px1, py1, px2, py2 = rect_to_pixels(p_rect, tw, th)
        tile[py1:py2, px1:px2] = 0

    return tile, vp
