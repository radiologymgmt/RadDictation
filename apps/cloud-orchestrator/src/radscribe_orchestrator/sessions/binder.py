"""Firestore-backed FIFO unlinked-marking queue and bidirectional (-15s to +5s) voice-to-caliper binder."""

from __future__ import annotations

import re
from dataclasses import dataclass

from radscribe_schemas import (
    MarkingEvent,
    MarkingEventType,
    QAConfig,
    Session,
    StudyContext,
)

from ..store import StateStore

_INSERT_LAST_RE = re.compile(r"\b(insert\s+(last|measurement|caliper))\b", re.IGNORECASE)
_INSERT_ALL_RE = re.compile(r"\b(insert\s+all(\s+measurements|\s+calipers)?)\b", re.IGNORECASE)


@dataclass
class BindingOutcome:
    bound_marking_ids: list[str]
    requires_disambiguation: bool
    candidate_marking_ids: list[str]
    reason: str


def enqueue_marking(store: StateStore, session: Session, marking: MarkingEvent) -> Session:
    """Persist new CURRENT marking into the session's Firestore-backed FIFO unlinked queue."""
    queue = list(session.unlinked_marking_queue)
    if marking.event_type == MarkingEventType.DELETED:
        queue = [mid for mid in queue if mid != marking.marking_id]
    elif marking.hud.study_context != StudyContext.PRIOR and not marking.cited_in_report:
        if marking.marking_id not in queue:
            queue.append(marking.marking_id)
    updated = session.model_copy(update={"unlinked_marking_queue": queue})
    return store.upsert_session(updated)


def dequeue_markings(store: StateStore, session: Session, marking_ids: list[str]) -> Session:
    removed = set(marking_ids)
    queue = [mid for mid in session.unlinked_marking_queue if mid not in removed]
    updated = session.model_copy(update={"unlinked_marking_queue": queue})
    return store.upsert_session(updated)


def bind_transcript_to_calipers(
    *,
    store: StateStore,
    session: Session,
    transcript_text: str,
    transcript_ts_ms: int,
    qa_config: QAConfig,
) -> BindingOutcome:
    """Match finalized dictation against the session's FIFO unlinked caliper queue.

    Supports:
    - Explicit voice commands ('insert last', 'insert all')
    - Bidirectional time window (-lookback_sec to +lookahead_sec)
    - Explicit disambiguation when >1 unlinked caliper exists in the window
    """
    unlinked_markings: list[MarkingEvent] = []
    for mid in session.unlinked_marking_queue:
        m = store.get_marking(session.session_id, mid)
        if m and m.event_type != MarkingEventType.DELETED and not m.cited_in_report:
            unlinked_markings.append(m)

    if not unlinked_markings:
        return BindingOutcome([], False, [], "no_unlinked_markings")

    if _INSERT_ALL_RE.search(transcript_text):
        ids = [m.marking_id for m in unlinked_markings]
        dequeue_markings(store, session, ids)
        return BindingOutcome(ids, False, ids, "explicit_insert_all")

    if _INSERT_LAST_RE.search(transcript_text):
        last_id = unlinked_markings[-1].marking_id
        dequeue_markings(store, session, [last_id])
        return BindingOutcome([last_id], False, [last_id], "explicit_insert_last")

    lookback_ms = qa_config.voice_window_lookback_sec * 1000
    lookahead_ms = qa_config.voice_window_lookahead_sec * 1000
    candidates = [
        m
        for m in unlinked_markings
        if (transcript_ts_ms - lookback_ms) <= m.client_ts_ms <= (transcript_ts_ms + lookahead_ms)
    ]

    if len(candidates) == 0:
        return BindingOutcome([], False, [], "no_markings_in_bidirectional_window")

    if len(candidates) == 1:
        chosen = candidates[0].marking_id
        dequeue_markings(store, session, [chosen])
        return BindingOutcome([chosen], False, [chosen], "single_window_match")

    # Multiple unlinked calipers in window -> surface explicit disambiguation instead of silent guess
    candidate_ids = [m.marking_id for m in candidates]
    return BindingOutcome([], True, candidate_ids, "multiple_candidates_require_disambiguation")
