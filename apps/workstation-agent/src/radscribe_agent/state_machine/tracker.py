"""Capture State Machine (IDLE -> ACTIVE -> SETTLED) for real-world PACS annotation workflows.

Supports:
- Drag-and-release calipers
- Multi-click calipers (click-move-click, 3-4 click bidirectional, N-click polygons + double-click)
- Keyboard-finalized text callouts (Enter / Escape)
- Verified post-keystroke Undo/Delete reconciliation (Ctrl+Z / Delete)
"""

from __future__ import annotations

from enum import StrEnum
from typing import Optional

import numpy as np
from radscribe_schemas import (
    CalibrationProfile,
    MarkingEvent,
    MarkingEventType,
    NormalizedRect,
    QuadrantId,
)

from ..calibration.profile import crop_viewport_with_phi_mask, resolve_quadrant
from ..capture.screen import ScreenCapturer
from ..ocr.delta_isolation import detect_removed_marking_id
from ..ocr.pipeline import MarkingCapturePipeline


class CaptureState(StrEnum):
    IDLE = "IDLE"
    ACTIVE = "ACTIVE"
    SETTLED = "SETTLED"


class CaptureStateMachine:
    def __init__(
        self,
        *,
        capturer: ScreenCapturer,
        profile: CalibrationProfile,
        pipeline: MarkingCapturePipeline,
        session_id: str,
        workstation_id: str,
        settle_debounce_ms: int = 180,
    ) -> None:
        self._capturer = capturer
        self._profile = profile
        self._pipeline = pipeline
        self._session_id = session_id
        self._workstation_id = workstation_id
        self._settle_debounce_ms = settle_debounce_ms

        self.state: CaptureState = CaptureState.IDLE
        self._before_frame: Optional[np.ndarray] = None
        self._active_quadrant: Optional[QuadrantId] = None
        self._last_interaction_ms: int = 0
        self._seq: int = 0
        # Active markings per quadrant for verified Ctrl+Z undo reconciliation
        self._active_bboxes: dict[QuadrantId, dict[str, NormalizedRect]] = {}

    def on_pointer_down(self, norm_x: float, norm_y: float, ts_ms: int) -> None:
        vp = resolve_quadrant(self._profile, norm_x, norm_y)
        if vp is None:
            return
        if self.state == CaptureState.IDLE:
            rect = self._capturer.get_active_window_rect()
            self._before_frame = self._capturer.grab_region(rect)
            self._active_quadrant = vp.quadrant_id
            self.state = CaptureState.ACTIVE
        self._last_interaction_ms = ts_ms

    def on_pointer_up(self, ts_ms: int, is_double_click: bool = False) -> Optional[MarkingEvent]:
        if self.state != CaptureState.ACTIVE:
            return None
        self._last_interaction_ms = ts_ms
        if is_double_click:
            return self.finalize_settled(ts_ms)
        return None

    def on_key_commit(self, ts_ms: int) -> Optional[MarkingEvent]:
        """Finalize keyboard-driven text callouts on Enter."""
        if self.state != CaptureState.ACTIVE:
            return None
        return self.finalize_settled(ts_ms)

    def poll_settle(self, now_ts_ms: int) -> Optional[MarkingEvent]:
        """Settle multi-click or drag interactions once quiet for settle_debounce_ms."""
        if self.state != CaptureState.ACTIVE:
            return None
        if (now_ts_ms - self._last_interaction_ms) >= self._settle_debounce_ms:
            return self.finalize_settled(now_ts_ms)
        return None

    def finalize_settled(self, ts_ms: int) -> Optional[MarkingEvent]:
        if self._before_frame is None or self._active_quadrant is None:
            self.state = CaptureState.IDLE
            return None

        self.state = CaptureState.SETTLED
        rect = self._capturer.get_active_window_rect()
        after_frame = self._capturer.grab_region(rect)

        self._seq += 1
        event = self._pipeline.process_frame_pair(
            before_frame_rgb=self._before_frame,
            after_frame_rgb=after_frame,
            quadrant_id=self._active_quadrant,
            session_id=self._session_id,
            workstation_id=self._workstation_id,
            sequence_num=self._seq,
        )
        if event is not None and event.bbox_normalized is not None:
            self._active_bboxes.setdefault(self._active_quadrant, {})[event.marking_id] = event.bbox_normalized

        self._before_frame = None
        self._active_quadrant = None
        self.state = CaptureState.IDLE
        return event

    def on_undo_or_delete_key(self, quadrant_id: Optional[QuadrantId] = None) -> Optional[MarkingEvent]:
        """Reconcile Ctrl+Z / Delete via lightweight post-keystroke tile diff against active bboxes."""
        rect = self._capturer.get_active_window_rect()
        frame = self._capturer.grab_region(rect)
        quadrants = [quadrant_id] if quadrant_id else list(self._active_bboxes.keys())

        for qid in quadrants:
            bboxes = self._active_bboxes.get(qid)
            if not bboxes:
                continue
            tile, _ = crop_viewport_with_phi_mask(frame, self._profile, qid)
            removed_id = detect_removed_marking_id(tile, bboxes)
            if removed_id:
                del bboxes[removed_id]
                self._seq += 1
                return MarkingEvent(
                    event_type=MarkingEventType.DELETED,
                    session_id=self._session_id,
                    workstation_id=self._workstation_id,
                    sequence_num=self._seq,
                    marking_id=removed_id,
                    quadrant=qid,
                )
        return None
