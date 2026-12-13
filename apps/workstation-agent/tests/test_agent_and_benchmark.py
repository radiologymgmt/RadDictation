"""Step 3 Verification Gate: HSV delta isolation, state machine, undo diffing, and golden-image <150ms P95 benchmark."""

from __future__ import annotations

import statistics
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "event-schemas" / "python"))
sys.path.insert(0, str(ROOT / "apps" / "workstation-agent" / "src"))

from radscribe_agent.calibration.profile import load_calibration_profile  # noqa: E402
from radscribe_agent.capture.screen import ReplayCapturer  # noqa: E402
from radscribe_agent.ocr.delta_isolation import isolate_annotation_delta  # noqa: E402
from radscribe_agent.ocr.pipeline import MarkingCapturePipeline, PixelTemplateOCREngine  # noqa: E402
from radscribe_agent.state_machine.tracker import CaptureState, CaptureStateMachine  # noqa: E402
from radscribe_schemas import EstimatedSide, MarkingEventType, PrimitiveType, QuadrantId, StudyContext  # noqa: E402


def _render_synthetic_2x2_frame(
    width: int = 1600,
    height: int = 1000,
    caliper_text: str | None = None,
    caliper_color: tuple[int, int, int] = (250, 204, 21),
    caliper_x_frac: float = 0.28,
    caliper_y_frac: float = 0.44,
    series: int = 4,
    image: int = 112,
    study_label: str = "CURRENT 2026-12-10",
    brightness_shift: int = 0,
) -> np.ndarray:
    """Render a realistic grayscale 2x2 CT frame with HUDs, PHI banner, and optional colored caliper."""
    img = Image.new("RGB", (width, height), (0, 0, 0))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=16)

    # Global PHI top bar (should be blacked out by PHI mask)
    draw.rectangle((0, 0, width, int(height * 0.04)), fill=(15, 23, 42))
    draw.text((12, 10), "PHI PATIENT DOE JANE MRN-999999", fill=(220, 220, 220), font=font)

    # Top-left quadrant rect matches calibration_mock_pacs_2x2.json: x=0..0.5, y=0.04..0.52
    qx1, qy1 = 0, int(height * 0.04)
    qw, qh = int(width * 0.5), int(height * 0.48)

    # Grayscale CT body + lungs
    base_gray = max(0, min(255, 58 + brightness_shift))
    lung_gray = max(0, min(255, 18 + brightness_shift))
    draw.ellipse((qx1 + 140, qy1 + 80, qx1 + qw - 140, qy1 + qh - 80), fill=(base_gray, base_gray, base_gray))
    draw.ellipse((qx1 + 190, qy1 + 120, qx1 + 360, qy1 + qh - 120), fill=(lung_gray, lung_gray, lung_gray))
    draw.ellipse((qx1 + 430, qy1 + 120, qx1 + 600, qy1 + qh - 120), fill=(lung_gray, lung_gray, lung_gray))

    # Tile PHI banner (top-left of tile, masked out by calibration)
    draw.text((qx1 + 10, qy1 + 8), "PATIENT NAME REDACTED", fill=(180, 180, 180), font=font)

    # HUD: Series/Image (bottom-left of tile: x=0.01..0.35, y=0.80..0.98)
    draw.text((qx1 + int(qw * 0.03), qy1 + int(qh * 0.85)), f"Se: {series} Im: {image}", fill=(245, 245, 245), font=font)

    # HUD: Study Date (top-right of tile: x=0.65..0.98, y=0.02..0.16)
    draw.text((qx1 + int(qw * 0.67), qy1 + int(qh * 0.06)), study_label, fill=(245, 245, 245), font=font)

    # Orientation markers (Axial CT: R on viewer-left, L on viewer-right)
    draw.text((qx1 + int(qw * 0.02), qy1 + int(qh * 0.48)), "R", fill=(235, 235, 235), font=font)
    draw.text((qx1 + int(qw * 0.94), qy1 + int(qh * 0.48)), "L", fill=(235, 235, 235), font=font)

    if caliper_text:
        cx = qx1 + int(qw * caliper_x_frac)
        cy = qy1 + int(qh * caliper_y_frac)
        draw.line((cx - 18, cy, cx + 18, cy), fill=caliper_color, width=2)
        draw.text((cx + 22, cy - 6), caliper_text, fill=caliper_color, font=font)

    return np.asarray(img, dtype=np.uint8)


def test_hsv_isolation_keeps_thin_caliper_and_rejects_window_level_scroll() -> None:
    before = _render_synthetic_2x2_frame()
    after_caliper = _render_synthetic_2x2_frame(caliper_text="4.2 mm")
    after_wl_drag = _render_synthetic_2x2_frame(brightness_shift=45)

    # Crop top-left tile directly
    h, w = before.shape[:2]
    b_tile = before[int(h * 0.04) : int(h * 0.52), 0 : int(w * 0.5)]
    c_tile = after_caliper[int(h * 0.04) : int(h * 0.52), 0 : int(w * 0.5)]
    wl_tile = after_wl_drag[int(h * 0.04) : int(h * 0.52), 0 : int(w * 0.5)]

    res_ok = isolate_annotation_delta(b_tile, c_tile)
    assert res_ok.accepted is True
    assert res_ok.overlay_pixel_count >= 18

    # Empty click (identical frames) rejected
    res_empty = isolate_annotation_delta(b_tile, b_tile.copy())
    assert res_empty.accepted is False

    # Window/level drag across CT pixels rejected (>15% change)
    res_wl = isolate_annotation_delta(b_tile, wl_tile)
    assert res_wl.accepted is False
    assert res_wl.reason == "rejected_scroll_or_window_level"


def test_state_machine_multi_click_settle_and_verified_undo() -> None:
    profile = load_calibration_profile(ROOT / "seeds" / "calibration_mock_pacs_2x2.json")
    ocr = PixelTemplateOCREngine()
    pipeline = MarkingCapturePipeline(profile=profile, ocr_engine=ocr, current_study_date="2026-12-10")

    f_before = _render_synthetic_2x2_frame()
    f_after = _render_synthetic_2x2_frame(caliper_text="18.4 mm", caliper_x_frac=0.28)
    f_undone = _render_synthetic_2x2_frame()

    capturer = ReplayCapturer(frames=[f_before, f_after, f_undone])
    sm = CaptureStateMachine(
        capturer=capturer,
        profile=profile,
        pipeline=pipeline,
        session_id="sess_bench",
        workstation_id="ws_bench",
        settle_debounce_ms=180,
    )

    # Multi-click bidirectional/caliper workflow: click 1 at t=100, click 2 at t=200 -> stays ACTIVE until settled
    sm.on_pointer_down(0.15, 0.25, ts_ms=100)
    assert sm.state == CaptureState.ACTIVE
    assert sm.on_pointer_up(ts_ms=120) is None
    sm.on_pointer_down(0.18, 0.26, ts_ms=200)
    assert sm.poll_settle(now_ts_ms=300) is None  # Only 100ms elapsed (<180ms debounce)

    # Quiet for 200ms -> settles and emits MarkingEvent
    created = sm.poll_settle(now_ts_ms=400)
    assert created is not None
    assert created.event_type == MarkingEventType.CREATED
    assert created.quadrant == QuadrantId.TOP_LEFT
    assert created.measurement is not None
    assert created.measurement.canonical_mm == 18.4
    assert created.hud.series_number == 4
    assert created.hud.image_number == 112
    assert created.hud.study_context == StudyContext.CURRENT
    # Viewer-left (0.28) on axial CT with left_edge='R' -> patient RIGHT
    assert created.estimated_side == EstimatedSide.RIGHT

    # Ctrl+Z undo reconciliation verifies caliper actually vanished from tile
    deleted = sm.on_undo_or_delete_key(QuadrantId.TOP_LEFT)
    assert deleted is not None
    assert deleted.event_type == MarkingEventType.DELETED
    assert deleted.marking_id == created.marking_id


def test_golden_image_ocr_accuracy_and_under_150ms_p95_latency() -> None:
    """Verification gate: decimal OCR accuracy + <150ms P95 end-to-end local processing latency."""
    profile = load_calibration_profile(ROOT / "seeds" / "calibration_mock_pacs_2x2.json")
    ocr = PixelTemplateOCREngine()
    pipeline = MarkingCapturePipeline(profile=profile, ocr_engine=ocr, current_study_date="2026-12-10")

    before = _render_synthetic_2x2_frame()
    cases = [
        ("18.4 mm", 18.4, None, PrimitiveType.LINEAR_CALIPER, 0.26, EstimatedSide.RIGHT),
        ("16.0 x 11.4 mm", 16.0, 11.4, PrimitiveType.BIDIRECTIONAL_CALIPER, 0.72, EstimatedSide.LEFT),
        ("2.1 cm", 21.0, None, PrimitiveType.LINEAR_CALIPER, 0.28, EstimatedSide.RIGHT),
        ("9.5 mm", 9.5, None, PrimitiveType.LINEAR_CALIPER, 0.74, EstimatedSide.LEFT),
    ]

    latencies_ms: list[float] = []
    for run in range(3):  # 12 total timed captures for meaningful P95
        for idx, (label, exp_mm, exp_short, exp_prim, x_frac, exp_side) in enumerate(cases):
            after = _render_synthetic_2x2_frame(caliper_text=label, caliper_x_frac=x_frac)
            ev = pipeline.process_frame_pair(
                before_frame_rgb=before,
                after_frame_rgb=after,
                quadrant_id=QuadrantId.TOP_LEFT,
                session_id="bench",
                workstation_id="ws_bench",
                sequence_num=run * 10 + idx,
            )
            assert ev is not None, f"Failed to isolate {label}"
            assert ev.measurement is not None, f"Failed to parse OCR for {label}"
            assert ev.measurement.canonical_mm == exp_mm, f"Expected {exp_mm}mm for {label}, got {ev.measurement}"
            if exp_short is not None:
                assert ev.measurement.short_axis_mm == exp_short
            assert ev.primitive_type == exp_prim
            assert ev.estimated_side == exp_side
            assert ev.ocr_latency_ms is not None
            latencies_ms.append(ev.ocr_latency_ms)

    latencies_ms.sort()
    p95_idx = max(0, int(len(latencies_ms) * 0.95) - 1)
    p95_ms = latencies_ms[p95_idx]
    median_ms = statistics.median(latencies_ms)
    print(f"Golden OCR benchmark (n={len(latencies_ms)}): median={median_ms:.1f}ms, P95={p95_ms:.1f}ms")
    assert p95_ms < 150.0, f"P95 latency {p95_ms:.1f}ms exceeded 150ms SLA"


def test_dual_monitor_enumeration_selection_and_per_monitor_calibration() -> None:
    """Verify Monitor 1, Monitor 2, and Both Monitors selection + independent per-monitor calibration."""
    from radscribe_agent.capture.screen import resolve_active_monitor_ids
    from radscribe_agent.transport.streamer import DualPathStreamer
    from radscribe_schemas import MonitorCalibration, MonitorSelectionMode

    base = load_calibration_profile(ROOT / "seeds" / "calibration_mock_pacs_2x2.json")
    dual_profile = base.model_copy(
        update={
            "monitor_selection_mode": MonitorSelectionMode.BOTH,
            "monitors": [
                MonitorCalibration(
                    monitor_id="monitor_1",
                    label="Monitor 1 — Left Diagnostic",
                    layout_mode=base.layout_mode,
                    study_context_hint=StudyContext.CURRENT,
                    dpi_scale=1.0,
                    global_phi_redaction_rects=base.global_phi_redaction_rects,
                    viewports=base.viewports,
                ),
                MonitorCalibration(
                    monitor_id="monitor_2",
                    label="Monitor 2 — Right Comparison",
                    layout_mode=base.layout_mode,
                    study_context_hint=StudyContext.PRIOR,
                    dpi_scale=1.25,
                    global_phi_redaction_rects=base.global_phi_redaction_rects,
                    viewports=base.viewports,
                ),
            ],
        }
    )

    m1_before = _render_synthetic_2x2_frame(study_label="CURRENT 2026-12-10")
    m1_after = _render_synthetic_2x2_frame(caliper_text="14.2 mm", study_label="CURRENT 2026-12-10")
    m2_before = _render_synthetic_2x2_frame(study_label="2025-11-02")
    m2_after = _render_synthetic_2x2_frame(caliper_text="11.0 mm", study_label="2025-11-02")

    capturer = ReplayCapturer(frames=[m1_before, m1_after], secondary_frames=[m2_before, m2_after])
    monitors = capturer.list_monitors()
    assert [m.monitor_id for m in monitors] == ["monitor_1", "monitor_2"]
    assert resolve_active_monitor_ids(monitors, MonitorSelectionMode.MONITOR_1) == ["monitor_1"]
    assert resolve_active_monitor_ids(monitors, MonitorSelectionMode.MONITOR_2) == ["monitor_2"]
    assert resolve_active_monitor_ids(monitors, MonitorSelectionMode.BOTH) == ["monitor_1", "monitor_2"]

    streamer = DualPathStreamer(monitors=monitors, selection_mode=MonitorSelectionMode.BOTH)
    assert streamer.active_monitors == ["monitor_1", "monitor_2"]
    assert streamer.set_monitor_selection(MonitorSelectionMode.MONITOR_2) == ["monitor_2"]
    assert streamer.set_monitor_selection(MonitorSelectionMode.MONITOR_1) == ["monitor_1"]
    assert streamer.set_monitor_selection(MonitorSelectionMode.BOTH) == ["monitor_1", "monitor_2"]

    pipeline = MarkingCapturePipeline(profile=dual_profile, ocr_engine=PixelTemplateOCREngine())
    ev_m1 = pipeline.process_frame_pair(
        before_frame_rgb=m1_before,
        after_frame_rgb=m1_after,
        quadrant_id=QuadrantId.TOP_LEFT,
        session_id="sess_dual",
        workstation_id="ws_dual",
        sequence_num=1,
        monitor_id="monitor_1",
    )
    ev_m2 = pipeline.process_frame_pair(
        before_frame_rgb=m2_before,
        after_frame_rgb=m2_after,
        quadrant_id=QuadrantId.TOP_LEFT,
        session_id="sess_dual",
        workstation_id="ws_dual",
        sequence_num=2,
        monitor_id="monitor_2",
    )
    assert ev_m1 is not None and ev_m1.monitor_id == "monitor_1"
    assert ev_m1.hud.study_context == StudyContext.CURRENT
    assert ev_m1.measurement is not None and ev_m1.measurement.canonical_mm == 14.2

    assert ev_m2 is not None and ev_m2.monitor_id == "monitor_2"
    assert ev_m2.display_label == "Monitor 2 — Right Comparison"
    assert ev_m2.hud.study_context == StudyContext.PRIOR
    assert ev_m2.measurement is not None and ev_m2.measurement.canonical_mm == 11.0
