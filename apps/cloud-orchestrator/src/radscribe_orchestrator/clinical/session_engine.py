"""Stateless Firestore-backed structured dictation session engine with 40-step undo history."""

from __future__ import annotations

import base64
import io
import re
import time
import wave
from datetime import datetime, timezone
from typing import Any, Optional

from radscribe_schemas import (
    ClinicalVoiceMacro,
    CriticalCommMethod,
    CriticalCommunicationLog,
    DeltaOp,
    DeltaOpAction,
    ExamScheduleItem,
    FieldState,
    Laterality,
    LatencyMetrics,
    PatientContext,
    PriorComparisonEntry,
    PriorStudySummary,
    SessionDictationState,
    StyleProfile,
    TranscriptUtterance,
    USMeasurementBatchEvent,
    USMeasurementRow,
    now_ms,
)

from ..config.ai_guard import RuntimeFlagsGuard
from ..dictation.provider import TranscriptionProvider, transcribe_audio_gated
from ..math.longitudinal import compute_longitudinal_delta
from ..settings import Settings
from ..store import StateStore
from .delta_router import (
    remap_fields_to_template,
    route_utterance_to_deltas,
    synthesize_impression_draft,
)
from .prior_comparison_parser import merge_pacs_prior_headers
from .safety_and_guidelines import (
    evaluate_guidelines,
    evaluate_pre_sign_parity,
    parse_fast_command,
    validate_delta_ops,
)
from .templates import (
    DEFAULT_STYLE_PROFILE,
    build_default_fields,
    create_default_patient_context,
    get_clinical_template,
    infer_template_id_for_exam,
)
from .us_measurement_parser import (
    apply_us_measurements_to_fields,
    check_us_discrepancies,
    parse_ge_logiq_e10_table_text,
    parse_sonographer_worksheet_text,
)

MAX_UNDO_DEPTH = 40


def wrap_pcm16_as_wav(pcm_bytes: bytes, sample_rate_hz: int = 16000) -> bytes:
    """Wrap raw 16kHz mono int16 PCM bytes in a canonical WAV container for STT V2."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate_hz)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


class DictationSessionEngine:
    """Stateless orchestrator for structured dictation turns backed by StateStore (Firestore)."""

    def __init__(
        self,
        *,
        store: StateStore,
        ai_guard: RuntimeFlagsGuard,
        stt_provider: TranscriptionProvider,
        settings: Settings,
    ) -> None:
        self._store = store
        self._ai_guard = ai_guard
        self._stt = stt_provider
        self._cfg = settings

    def get_or_create_state(self, session_id: str, template_id: str = "ct_cap_default") -> SessionDictationState:
        existing = self._store.get_dictation_state(session_id)
        if existing is not None:
            return existing
        tpl = get_clinical_template(template_id)
        state = SessionDictationState(
            session_id=session_id,
            template_id=tpl.template_id,
            patient_context=create_default_patient_context(tpl.template_id),
            style_profile=DEFAULT_STYLE_PROFILE,
            fields=build_default_fields(tpl),
            updated_at=datetime.now(timezone.utc),
        )
        return self._store.upsert_dictation_state(state)

    def _push_undo_snapshot(self, state: SessionDictationState) -> int:
        snapshot = {fid: fs.model_dump(mode="json") for fid, fs in state.fields.items()}
        return self._store.push_dictation_undo(state.session_id, snapshot, max_depth=MAX_UNDO_DEPTH)

    def _recompute_derived(self, state: SessionDictationState) -> SessionDictationState:
        tpl = get_clinical_template(state.template_id)
        cds_on = self._ai_guard.evaluate().flags.cds_assist_enabled
        parity = evaluate_pre_sign_parity(
            template=tpl,
            fields=state.fields,
            patient_context=state.patient_context,
        )
        guidelines = evaluate_guidelines(
            template=tpl,
            fields=state.fields,
            existing_guidelines=state.guidelines,
            cds_assist_enabled=cds_on,
        )
        updated = state.model_copy(
            update={
                "parity_issues": parity,
                "guidelines": guidelines,
                "updated_at": datetime.now(timezone.utc),
            }
        )
        return self._store.upsert_dictation_state(updated)

    def _apply_ops_to_fields(
        self,
        state: SessionDictationState,
        ops: list[DeltaOp],
        utterance_id: str,
    ) -> dict[str, FieldState]:
        tpl = get_clinical_template(state.template_id)
        def_map = {f.field_id: f for f in tpl.fields}
        fields = {k: v.model_copy(deep=True) for k, v in state.fields.items()}

        for op in ops:
            fdef = def_map.get(op.field_id)
            if not fdef:
                continue
            current = fields.get(op.field_id) or FieldState(
                field_id=op.field_id,
                text=fdef.default_normal,
                laterality=fdef.anatomy_side,
            )
            if op.action == DeltaOpAction.CLEAR:
                fields[op.field_id] = FieldState(
                    field_id=op.field_id,
                    text=fdef.default_normal,
                    is_abnormal=False,
                    is_modified=False,
                    laterality=fdef.anatomy_side,
                    measurements=[],
                    source_utterance_ids=[],
                )
                continue

            if op.action == DeltaOpAction.APPEND and current.is_modified:
                new_text = f"{current.text.rstrip()} {op.value.strip()}".strip()
                new_meas = list(current.measurements) + list(op.measurements)
                new_sources = list(dict.fromkeys([*current.source_utterance_ids, utterance_id]))
            else:
                new_text = op.value.strip() or fdef.default_normal
                new_meas = list(op.measurements)
                new_sources = list(dict.fromkeys([*current.source_utterance_ids, utterance_id]))

            # Apply approved hard-coded replacements from active StyleProfile + practice standard (<1ms, $0.00 AI)
            for old_p, new_p in state.style_profile.hardcoded_replacements.items():
                if old_p and old_p in new_text:
                    new_text = new_text.replace(old_p, new_p)
            for sp in self._store.list_style_profiles():
                if sp.profile_id == "style_practice_default":
                    for old_p, new_p in sp.hardcoded_replacements.items():
                        if old_p and old_p in new_text:
                            new_text = new_text.replace(old_p, new_p)

            fields[op.field_id] = FieldState(
                field_id=op.field_id,
                text=new_text,
                is_abnormal=not op.is_negated,
                is_modified=True,
                laterality=op.laterality if op.laterality != Laterality.UNSPECIFIED else current.laterality,
                measurements=new_meas,
                source_utterance_ids=new_sources,
            )
        return fields

    def serialize_sync_payload(self, state: SessionDictationState) -> dict[str, Any]:
        macros = self._store.list_voice_macros()
        return {
            "type": "state_sync",
            "sessionId": state.session_id,
            "templateId": state.template_id,
            "patientContext": state.patient_context.model_dump(mode="json"),
            "styleProfile": state.style_profile.model_dump(mode="json"),
            "fields": {k: v.model_dump(mode="json") for k, v in state.fields.items()},
            "utterances": [u.model_dump(mode="json") for u in state.utterances[-60:]],
            "safetyFlags": [f.model_dump(mode="json") for f in state.safety_flags],
            "guidelines": [g.model_dump(mode="json") for g in state.guidelines],
            "macros": [m.model_dump(mode="json") for m in macros],
            "parityIssues": [p.model_dump(mode="json") for p in state.parity_issues],
            "criticalComms": [c.model_dump(mode="json") for c in state.critical_comms],
            "usMeasurements": [m.model_dump(mode="json") for m in state.us_measurements],
            "usPagesCaptured": list(state.us_pages_captured),
            "usTotalPages": state.us_total_pages,
            "usDiscrepancies": [d.model_dump(mode="json") for d in state.us_discrepancies],
            "priorComparisons": [p.model_dump(mode="json") for p in state.prior_comparisons],
            "crossPatientWarning": state.cross_patient_warning,
            "draftedImpression": state.drafted_impression,
            "canUndo": state.undo_depth > 0,
            "lastMetrics": state.last_metrics.model_dump(mode="json") if state.last_metrics else None,
            "activeMonitors": state.active_monitors,
            "cdsAssistEnabled": self._ai_guard.evaluate().flags.cds_assist_enabled,
        }

    def process_text_utterance(
        self,
        *,
        session_id: str,
        text: str,
        source: str = "text_input",
        vad_ms: float = 0.0,
        stage1_asr_ms: float = 0.0,
    ) -> SessionDictationState:
        t0 = time.perf_counter()
        state = self.get_or_create_state(session_id)
        tpl = get_clinical_template(state.template_id)
        clean_text = text.strip()
        if not clean_text:
            return state

        # 1. Deterministic fast-path voice commands (<10ms)
        cmd = parse_fast_command(clean_text)
        if cmd is not None:
            utt = TranscriptUtterance(
                text=clean_text,
                timestamp_ms=now_ms(),
                source=source if source in ("mic_pcm", "text_input", "sample_case") else "text_input",  # type: ignore[arg-type]
                is_fast_command=True,
                command_action=cmd.action,
                total_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            )
            state = state.model_copy(update={"utterances": [*state.utterances, utt]})
            self._store.upsert_dictation_state(state)

            if cmd.action == "undo":
                return self.undo_last(session_id)
            if cmd.action == "insert_normal":
                return self.insert_normal_defaults(session_id)
            if cmd.action == "draft_impression":
                return self.draft_impression(session_id)
            if cmd.action == "accept_impression":
                if state.drafted_impression:
                    return self.apply_drafted_impression(session_id, state.drafted_impression)
                return self._recompute_derived(state)
            if cmd.action == "dismiss_impression":
                return self.dismiss_drafted_impression(session_id)
            if cmd.action == "compare_prior":
                return self.compare_prior_lesion(session_id)
            if cmd.action == "insert_guideline":
                first_unapplied = next((g for g in state.guidelines if not g.applied), None)
                if first_unapplied:
                    return self.insert_guideline(session_id, first_unapplied.guideline_id)
                return self._recompute_derived(state)
            if cmd.action == "clear_section" and cmd.argument:
                return self.clear_section_by_name(session_id, cmd.argument)
            if cmd.action == "apply_macro" and cmd.argument:
                macros = self._store.list_voice_macros()
                matched = next(
                    (m for m in macros if cmd.argument in m.trigger_phrase.lower() or cmd.argument in m.label.lower()),
                    None,
                )
                if matched:
                    return self.apply_macro(session_id, matched.macro_id)
                return self._recompute_derived(state)

        # 1b. Automatic sub-template / macro matching on natural free-speech dictation
        # Matches when a short/focused dictation turn directly names a sub-template trigger
        # (e.g., "hepatic steatosis", "simple renal cyst", "uncomplicated cholelithiasis")
        # without requiring the radiologist to prefix the word "macro".
        low_clean = re.sub(r"[.!?]+$", "", clean_text.lower()).strip()
        word_count = len(low_clean.split())
        if word_count <= 7 and not re.search(r"\d", low_clean):
            auto_macros = self._store.list_voice_macros()
            auto_matched = next(
                (
                    m
                    for m in auto_macros
                    if (tpl.modality in m.modalities or "CT_CAP" in m.modalities)
                    and (
                        low_clean == m.trigger_phrase.lower()
                        or low_clean == m.label.lower()
                        or m.trigger_phrase.lower() in low_clean
                    )
                ),
                None,
            )
            if auto_matched is not None:
                return self.apply_macro(session_id, auto_matched.macro_id)

        # 2. Route utterance into DeltaOp[] (Vertex AI IAM when AI ON, deterministic in standby)
        router_res = route_utterance_to_deltas(
            transcript=clean_text,
            template=tpl,
            style_profile=state.style_profile,
            guard=self._ai_guard,
            store=self._store,
            project_id=self._cfg.gcp_project_id,
            region=self._cfg.gcp_region,
            primary_model=self._cfg.vertex_ai_model,
            fallback_model=self._cfg.vertex_fallback_model,
            use_mock=self._cfg.use_mock_ai_adapters,
            session_id=session_id,
        )

        # 3. Post-LLM deterministic safety validator
        t_safe = time.perf_counter()
        cds_on = self._ai_guard.evaluate().flags.cds_assist_enabled
        validated_ops, new_flags = validate_delta_ops(
            ops=router_res.ops,
            transcript=clean_text,
            template=tpl,
            style_profile=state.style_profile,
            cds_assist_enabled=cds_on,
        )

        safety_ms = round((time.perf_counter() - t_safe) * 1000.0, 2)
        total_ms = round(vad_ms + stage1_asr_ms + (time.perf_counter() - t0) * 1000.0, 2)
        utt_id = f"utt_{now_ms()}"

        # If non-clinical / ambient speech produced no operations, omit it without mutating the report
        if not validated_ops:
            utt = TranscriptUtterance(
                utterance_id=utt_id,
                text=clean_text,
                timestamp_ms=now_ms(),
                source=source if source in ("mic_pcm", "text_input", "sample_case") else "text_input",  # type: ignore[arg-type]
                is_fast_command=True,
                command_action="omitted_non_clinical",
                total_ms=total_ms,
            )
            state = state.model_copy(update={"utterances": [*state.utterances, utt]})
            self._store.upsert_dictation_state(state)
            return state

        undo_depth = self._push_undo_snapshot(state)
        updated_fields = self._apply_ops_to_fields(state, validated_ops, utt_id)

        utt = TranscriptUtterance(
            utterance_id=utt_id,
            text=clean_text,
            timestamp_ms=now_ms(),
            source=source if source in ("mic_pcm", "text_input", "sample_case") else "text_input",  # type: ignore[arg-type]
            is_fast_command=False,
            total_ms=total_ms,
        )
        metrics = LatencyMetrics(
            vad_ms=vad_ms,
            stage1_asr_ms=stage1_asr_ms,
            stage2_router_ms=router_res.latency_ms,
            decisions_ms=0.0,
            safety_render_ms=safety_ms,
            total_e2e_ms=total_ms,
            prompt_tokens=router_res.prompt_tokens,
            output_tokens=router_res.output_tokens,
            cached_tokens=router_res.cached_tokens,
            model_used=router_res.model_used,
        )
        state = state.model_copy(
            update={
                "fields": updated_fields,
                "utterances": [*state.utterances, utt],
                "safety_flags": [*state.safety_flags, *new_flags],
                "undo_depth": undo_depth,
                "last_metrics": metrics,
            }
        )
        return self._recompute_derived(state)

    def process_pcm_audio(
        self,
        *,
        session_id: str,
        pcm_bytes: bytes,
        vad_ms: float = 0.0,
        sample_rate_hz: int = 16000,
    ) -> tuple[SessionDictationState, Optional[str]]:
        """Transcribe accumulated 16kHz int16 PCM via Kill-Switch-gated STT V2 and route deltas."""
        t_asr = time.perf_counter()
        wav_bytes = wrap_pcm16_as_wav(pcm_bytes, sample_rate_hz=sample_rate_hz)
        result = transcribe_audio_gated(
            audio_b64=base64.b64encode(wav_bytes).decode("ascii"),
            sample_rate_hz=sample_rate_hz,
            guard=self._ai_guard,
            store=self._store,
            provider=self._stt,
            model_name=self._cfg.stt_v2_model,
            session_id=session_id,
            provider_label="mock_stt" if self._cfg.use_mock_ai_adapters else "cloud_stt_v2",
        )
        asr_ms = round((time.perf_counter() - t_asr) * 1000.0, 2)
        if not result.transcript.strip():
            state = self.get_or_create_state(session_id)
            return state, (
                "Global AI Kill-Switch is OFF ($0.00 Standby). Enable AI in the top bar for live STT audio, "
                "or type/run deterministic utterances."
                if result.mode == "keyboard_fallback_zero_cost"
                else None
            )
        state = self.process_text_utterance(
            session_id=session_id,
            text=result.transcript,
            source="mic_pcm",
            vad_ms=vad_ms,
            stage1_asr_ms=asr_ms,
        )
        return state, None

    def undo_last(self, session_id: str) -> SessionDictationState:
        state = self.get_or_create_state(session_id)
        prev_snapshot, remaining = self._store.pop_dictation_undo(session_id)
        if prev_snapshot is None:
            return state
        restored_fields = {fid: FieldState.model_validate(raw) for fid, raw in prev_snapshot.items()}
        state = state.model_copy(update={"fields": restored_fields, "undo_depth": remaining})
        return self._recompute_derived(state)

    def insert_normal_defaults(self, session_id: str) -> SessionDictationState:
        state = self.get_or_create_state(session_id)
        tpl = get_clinical_template(state.template_id)
        undo_depth = self._push_undo_snapshot(state)
        fields = {k: v.model_copy(deep=True) for k, v in state.fields.items()}
        for fdef in tpl.fields:
            st = fields.get(fdef.field_id)
            if not st or not st.is_abnormal:
                fields[fdef.field_id] = FieldState(
                    field_id=fdef.field_id,
                    text=fdef.default_normal,
                    is_abnormal=False,
                    is_modified=True,
                    laterality=fdef.anatomy_side,
                )
        state = state.model_copy(update={"fields": fields, "undo_depth": undo_depth})
        return self._recompute_derived(state)

    def clear_section_by_name(self, session_id: str, query: str) -> SessionDictationState:
        state = self.get_or_create_state(session_id)
        tpl = get_clinical_template(state.template_id)
        q = query.lower().strip()
        target = next(
            (f for f in tpl.fields if q in f.field_id.lower() or q in f.label.lower() or any(q in kw for kw in f.keywords)),
            None,
        )
        if target is None:
            return state
        undo_depth = self._push_undo_snapshot(state)
        fields = {k: v.model_copy(deep=True) for k, v in state.fields.items()}
        fields[target.field_id] = FieldState(
            field_id=target.field_id,
            text=target.default_normal,
            is_abnormal=False,
            is_modified=False,
            laterality=target.anatomy_side,
        )
        state = state.model_copy(update={"fields": fields, "undo_depth": undo_depth})
        return self._recompute_derived(state)

    def apply_macro(self, session_id: str, macro_id: str) -> SessionDictationState:
        state = self.get_or_create_state(session_id)
        macros = self._store.list_voice_macros()
        macro = next((m for m in macros if m.macro_id == macro_id), None)
        if macro is None:
            return state
        tpl = get_clinical_template(state.template_id)
        # Smart cross-template field fallback (e.g. liver -> liver_biliary, kidneys -> kidneys_ureters)
        field_ids = [f.field_id for f in tpl.fields]
        if macro.field_id in field_ids:
            target_field_id = macro.field_id
        else:
            prefix = macro.field_id.split("_")[0]
            target_field_id = next(
                (fid for fid in field_ids if prefix in fid or fid in macro.field_id),
                tpl.fields[0].field_id,
            )
        undo_depth = self._push_undo_snapshot(state)
        utt_id = f"utt_macro_{now_ms()}"
        op = DeltaOp(
            action=DeltaOpAction.REPLACE,
            field_id=target_field_id,
            value=macro.text,
            laterality=macro.laterality,
            is_negated=not macro.is_abnormal,
        )
        fields = self._apply_ops_to_fields(state, [op], utt_id)
        utt = TranscriptUtterance(
            utterance_id=utt_id,
            text=f"Macro applied: {macro.label}",
            timestamp_ms=now_ms(),
            source="voice_macro",
            is_fast_command=True,
            command_action="apply_macro",
        )
        state = state.model_copy(
            update={"fields": fields, "utterances": [*state.utterances, utt], "undo_depth": undo_depth}
        )
        return self._recompute_derived(state)

    def compare_prior_lesion(self, session_id: str, lesion_id: Optional[str] = None) -> SessionDictationState:
        """Unified prior comparison: uses RadScribe's SI longitudinal delta engine when calipers/priors exist."""
        state = self.get_or_create_state(session_id)
        tpl = get_clinical_template(state.template_id)

        # 1. Try canonical RadScribe PACS marking + verified prior delta math first
        markings = self._store.list_markings(session_id)
        priors = [p for p in self._store.list_prior_markings() if p.verified]
        comparison_sentence: Optional[str] = None
        target_field_id = tpl.fields[0].field_id

        if markings and priors:
            latest_m = next((m for m in reversed(markings) if m.measurement and m.measurement.canonical_mm), None)
            matched_p = None
            if lesion_id and state.patient_context.prior_study:
                lesion = next((l for l in state.patient_context.prior_study.tracked_lesions if l.lesion_id == lesion_id), None)
                if lesion and lesion.prior_marking_id:
                    matched_p = next((p for p in priors if p.prior_marking_id == lesion.prior_marking_id), None)
                    target_field_id = lesion.field_id
            if matched_p is None:
                matched_p = priors[0]
            if latest_m is not None and matched_p is not None:
                delta = compute_longitudinal_delta(current=latest_m, prior=matched_p)
                comparison_sentence = f"Interval comparison: {delta.formatted_citation}."
                if matched_p.anatomy_section and any(f.field_id == matched_p.anatomy_section for f in tpl.fields):
                    target_field_id = matched_p.anatomy_section

        # 2. Fallback to tracked lesion in PatientContext prior summary (deterministic math)
        if comparison_sentence is None and state.patient_context.prior_study:
            prior_study = state.patient_context.prior_study
            lesions = prior_study.tracked_lesions
            chosen = next((l for l in lesions if l.lesion_id == lesion_id), lesions[0] if lesions else None)
            if chosen is not None:
                target_field_id = chosen.field_id if any(f.field_id == chosen.field_id for f in tpl.fields) else tpl.fields[0].field_id
                cur_field = state.fields.get(target_field_id)
                cur_mm: Optional[float] = None
                if cur_field and cur_field.measurements:
                    m0 = cur_field.measurements[0]
                    cur_mm = m0.value * 10.0 if m0.unit == "cm" else m0.value
                if cur_mm is not None and chosen.size_mm > 0:
                    diff = round(cur_mm - chosen.size_mm, 1)
                    pct = round((diff / chosen.size_mm) * 100.0, 1)
                    direction = "increased" if diff > 0.5 else ("decreased" if diff < -0.5 else "stable")
                    comparison_sentence = (
                        f"Compared to prior exam ({prior_study.study_date}), {chosen.label} is {direction} "
                        f"from {chosen.size_mm:.1f} mm to {cur_mm:.1f} mm ({diff:+.1f} mm, {pct:+.1f}%)."
                    )
                else:
                    comparison_sentence = (
                        f"Compared to prior exam ({prior_study.study_date}), prior {chosen.label} measured {chosen.size_mm:.1f} mm."
                    )
            else:
                comparison_sentence = f"Compared to prior exam ({prior_study.study_date}): {prior_study.summary}"

        if not comparison_sentence:
            return state

        undo_depth = self._push_undo_snapshot(state)
        utt_id = f"utt_cmp_{now_ms()}"
        op = DeltaOp(action=DeltaOpAction.APPEND, field_id=target_field_id, value=comparison_sentence, is_negated=False)
        fields = self._apply_ops_to_fields(state, [op], utt_id)
        utt = TranscriptUtterance(
            utterance_id=utt_id,
            text=comparison_sentence,
            timestamp_ms=now_ms(),
            source="prior_compare",
            is_fast_command=True,
            command_action="compare_prior",
        )
        state = state.model_copy(
            update={"fields": fields, "utterances": [*state.utterances, utt], "undo_depth": undo_depth}
        )
        return self._recompute_derived(state)

    def draft_impression(self, session_id: str) -> SessionDictationState:
        state = self.get_or_create_state(session_id)
        tpl = get_clinical_template(state.template_id)
        draft, _ = synthesize_impression_draft(
            template=tpl,
            fields=state.fields,
            style_profile=state.style_profile,
            guard=self._ai_guard,
            store=self._store,
            project_id=self._cfg.gcp_project_id,
            region=self._cfg.gcp_region,
            primary_model=self._cfg.vertex_ai_model,
            fallback_model=self._cfg.vertex_fallback_model,
            use_mock=self._cfg.use_mock_ai_adapters,
            session_id=session_id,
        )
        state = state.model_copy(update={"drafted_impression": draft})
        return self._recompute_derived(state)

    def apply_drafted_impression(self, session_id: str, text: str) -> SessionDictationState:
        state = self.get_or_create_state(session_id)
        undo_depth = self._push_undo_snapshot(state)
        utt_id = f"utt_imp_{now_ms()}"
        op = DeltaOp(action=DeltaOpAction.UPSERT, field_id="impression", value=text.strip(), is_negated=False)
        fields = self._apply_ops_to_fields(state, [op], utt_id)
        state = state.model_copy(update={"fields": fields, "drafted_impression": None, "undo_depth": undo_depth})
        return self._recompute_derived(state)

    def dismiss_drafted_impression(self, session_id: str) -> SessionDictationState:
        state = self.get_or_create_state(session_id)
        state = state.model_copy(update={"drafted_impression": None})
        return self._recompute_derived(state)

    def insert_guideline(self, session_id: str, guideline_id: str) -> SessionDictationState:
        state = self.get_or_create_state(session_id)
        target = next((g for g in state.guidelines if g.guideline_id == guideline_id), None)
        if target is None or target.applied:
            return state
        undo_depth = self._push_undo_snapshot(state)
        utt_id = f"utt_guide_{now_ms()}"
        op = DeltaOp(
            action=DeltaOpAction.APPEND,
            field_id="impression",
            value=target.recommendation_text,
            is_negated=False,
        )
        fields = self._apply_ops_to_fields(state, [op], utt_id)
        updated_guides = [
            g.model_copy(update={"applied": True}) if g.guideline_id == guideline_id else g for g in state.guidelines
        ]
        utt = TranscriptUtterance(
            utterance_id=utt_id,
            text=f"Guideline inserted ({target.guideline_name}): {target.recommendation_text}",
            timestamp_ms=now_ms(),
            source="guideline_insert",
            is_fast_command=True,
            command_action="insert_guideline",
        )
        state = state.model_copy(
            update={
                "fields": fields,
                "guidelines": updated_guides,
                "utterances": [*state.utterances, utt],
                "undo_depth": undo_depth,
            }
        )
        return self._recompute_derived(state)

    def log_critical_comm(
        self,
        session_id: str,
        communicated_to: str,
        method: str,
    ) -> SessionDictationState:
        state = self.get_or_create_state(session_id)
        crit_flag = next((f for f in state.safety_flags if f.code.value == "ACR_CRITICAL_FINDING" and not f.resolved), None)
        summary = crit_flag.message if crit_flag else "Critical imaging finding"
        try:
            comm_method = CriticalCommMethod(method)
        except ValueError:
            comm_method = CriticalCommMethod.PHONE
        log = CriticalCommunicationLog(
            communicated_to=communicated_to.strip() or "Ordering Physician",
            method=comm_method,
            timestamp_iso=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            finding_summary=summary,
        )
        updated_flags = [
            f.model_copy(update={"resolved": True, "resolution_action": "comm_logged"})
            if f.code.value == "ACR_CRITICAL_FINDING" and not f.resolved
            else f
            for f in state.safety_flags
        ]
        state = state.model_copy(
            update={"critical_comms": [*state.critical_comms, log], "safety_flags": updated_flags}
        )
        return self._recompute_derived(state)

    def resolve_safety_flag(self, session_id: str, flag_id: str, action: str) -> SessionDictationState:
        state = self.get_or_create_state(session_id)
        flag = next((f for f in state.safety_flags if f.flag_id == flag_id), None)
        if flag is None:
            return state
        fields = {k: v.model_copy(deep=True) for k, v in state.fields.items()}
        undo_depth = state.undo_depth
        if action == "swap_side" and flag.spoken_laterality and flag.target_laterality:
            st = fields.get(flag.field_id)
            if st is not None:
                undo_depth = self._push_undo_snapshot(state)
                swapped = re.sub(
                    rf"\b{flag.target_laterality.value}\b",
                    flag.spoken_laterality.value,
                    st.text,
                    flags=re.IGNORECASE,
                )
                fields[flag.field_id] = st.model_copy(update={"text": swapped, "laterality": flag.spoken_laterality})
        updated_flags = [
            f.model_copy(update={"resolved": True, "resolution_action": action}) if f.flag_id == flag_id else f  # type: ignore[arg-type]
            for f in state.safety_flags
        ]
        state = state.model_copy(update={"fields": fields, "safety_flags": updated_flags, "undo_depth": undo_depth})
        return self._recompute_derived(state)

    def manual_field_edit(self, session_id: str, field_id: str, text: str) -> SessionDictationState:
        state = self.get_or_create_state(session_id)
        tpl = get_clinical_template(state.template_id)
        fdef = next((f for f in tpl.fields if f.field_id == field_id), None)
        if fdef is None:
            return state
        undo_depth = self._push_undo_snapshot(state)
        fields = {k: v.model_copy(deep=True) for k, v in state.fields.items()}
        clean = text.strip()
        is_normal = clean == fdef.default_normal or not clean
        fields[field_id] = FieldState(
            field_id=field_id,
            text=clean or fdef.default_normal,
            is_abnormal=not is_normal,
            is_modified=not is_normal,
            laterality=fdef.anatomy_side,
            source_utterance_ids=fields[field_id].source_utterance_ids if field_id in fields else [],
        )
        state = state.model_copy(update={"fields": fields, "undo_depth": undo_depth})
        return self._recompute_derived(state)

    def update_patient_context(self, session_id: str, patch: dict[str, Any]) -> SessionDictationState:
        state = self.get_or_create_state(session_id)
        merged = {**state.patient_context.model_dump(mode="python"), **patch}
        ctx = PatientContext.model_validate(merged)
        state = state.model_copy(update={"patient_context": ctx})
        return self._recompute_derived(state)

    def select_schedule_exam(self, session_id: str, exam: ExamScheduleItem) -> SessionDictationState:
        target_tpl_id = exam.template_id or infer_template_id_for_exam(exam.modality, exam.exam_name)
        tpl = get_clinical_template(target_tpl_id)
        prior_summary = (
            PriorStudySummary(
                study_date=exam.prior_date,
                modality=exam.modality,
                summary=exam.prior_summary or f"Prior {exam.exam_name} available for comparison.",
                tracked_lesions=[],
            )
            if exam.prior_date
            else create_default_patient_context(tpl.template_id).prior_study
        )
        ctx = PatientContext(
            accession_number=exam.accession_number,
            patient_sex=exam.patient_sex,
            patient_age=exam.patient_age,
            comparison_enabled=bool(prior_summary),
            indication_override=exam.indication,
            prior_study=prior_summary,
        )
        current = self.get_or_create_state(session_id)
        self._store.clear_dictation_undo(session_id)
        state = SessionDictationState(
            session_id=session_id,
            template_id=tpl.template_id,
            patient_context=ctx,
            style_profile=current.style_profile,
            fields=build_default_fields(tpl),
            active_monitors=current.active_monitors,
            updated_at=datetime.now(timezone.utc),
        )
        return self._recompute_derived(state)

    def reset_session(self, session_id: str, template_id: str) -> SessionDictationState:
        current = self.get_or_create_state(session_id)
        tpl = get_clinical_template(template_id)
        self._store.clear_dictation_undo(session_id)
        state = SessionDictationState(
            session_id=session_id,
            template_id=tpl.template_id,
            patient_context=create_default_patient_context(tpl.template_id),
            style_profile=current.style_profile,
            fields=build_default_fields(tpl),
            active_monitors=current.active_monitors,
            updated_at=datetime.now(timezone.utc),
        )
        return self._recompute_derived(state)

    def preview_template_remap(self, session_id: str, target_template_id: str) -> tuple[list[DeltaOp], float]:
        state = self.get_or_create_state(session_id)
        target_tpl = get_clinical_template(target_template_id)
        return remap_fields_to_template(source_fields=state.fields, target_template=target_tpl)

    def apply_remapped_template(self, session_id: str, target_template_id: str, ops: list[DeltaOp]) -> SessionDictationState:
        current = self.get_or_create_state(session_id)
        target_tpl = get_clinical_template(target_template_id)
        self._store.clear_dictation_undo(session_id)
        base_state = SessionDictationState(
            session_id=session_id,
            template_id=target_tpl.template_id,
            patient_context=current.patient_context,
            style_profile=current.style_profile,
            fields=build_default_fields(target_tpl),
            utterances=current.utterances,
            active_monitors=current.active_monitors,
        )
        fields = self._apply_ops_to_fields(base_state, ops, f"utt_remap_{now_ms()}")
        state = base_state.model_copy(update={"fields": fields})
        return self._recompute_derived(state)

    def update_style_profile(self, session_id: str, profile: StyleProfile) -> SessionDictationState:
        state = self.get_or_create_state(session_id)
        self._store.upsert_style_profile(profile)
        state = state.model_copy(update={"style_profile": profile})
        return self._recompute_derived(state)

    def add_custom_macro(self, session_id: str, macro: ClinicalVoiceMacro) -> SessionDictationState:
        self._store.upsert_voice_macro(macro)
        return self.get_or_create_state(session_id)

    def update_active_monitors(self, session_id: str, active_monitors: list[str]) -> SessionDictationState:
        state = self.get_or_create_state(session_id)
        state = state.model_copy(update={"active_monitors": active_monitors})
        return self._recompute_derived(state)

    def ingest_us_measurements(
        self,
        *,
        session_id: str,
        raw_text: Optional[str] = None,
        source: str = "ge_logiq_e10_ocr",
        batch: Optional[USMeasurementBatchEvent] = None,
        ocr_latency_ms: float = 0.0,
    ) -> SessionDictationState:
        """Ingest GE LOGIQ E10 table (Page 1/2, 2/2, etc.) or Sonographer Worksheet into active US template."""
        state = self.get_or_create_state(session_id)
        tpl = get_clinical_template(state.template_id)

        if batch is None:
            text_in = (raw_text or "").strip()
            if not text_in:
                return state
            if source == "tech_worksheet":
                batch = parse_sonographer_worksheet_text(text_in)
            else:
                batch = parse_ge_logiq_e10_table_text(text_in, source=source, ocr_latency_ms=ocr_latency_ms)

        if not batch.rows:
            return state

        undo_depth = self._push_undo_snapshot(state)
        merged_map: dict[tuple[str, str], USMeasurementRow] = {
            (r.source, r.canonical_key): r for r in state.us_measurements
        }
        for row in batch.rows:
            merged_map[(row.source, row.canonical_key)] = row
        all_rows = list(merged_map.values())

        pages = sorted(set([*state.us_pages_captured, batch.page_number])) if batch.source != "tech_worksheet" else list(state.us_pages_captured)
        total_pages = max(state.us_total_pages, batch.total_pages) if batch.source != "tech_worksheet" else state.us_total_pages

        utt_id = f"utt_us_{now_ms()}"
        updated_fields, updated_fids = apply_us_measurements_to_fields(
            template=tpl,
            current_fields=state.fields,
            all_rows=all_rows,
            style_profile=state.style_profile,
            utterance_id=utt_id,
        )
        discrepancies = check_us_discrepancies(all_rows, tpl)

        label_src = "Tech Worksheet" if batch.source == "tech_worksheet" else f"GE LOGIQ E10 (Page {batch.page_number}/{batch.total_pages})"
        utt = TranscriptUtterance(
            utterance_id=utt_id,
            text=f"Imported {len(batch.rows)} measurement(s) from {label_src} -> {', '.join(updated_fids) or 'cross-check only'}",
            timestamp_ms=now_ms(),
            source="pacs_us_table",
            is_fast_command=True,
            command_action="ingest_us_table",
            total_ms=round(batch.ocr_latency_ms, 2),
        )
        state = state.model_copy(
            update={
                "fields": updated_fields,
                "us_measurements": all_rows,
                "us_pages_captured": pages,
                "us_total_pages": total_pages,
                "us_discrepancies": discrepancies,
                "utterances": [*state.utterances, utt],
                "undo_depth": undo_depth,
            }
        )
        return self._recompute_derived(state)

    def resolve_us_discrepancy(self, session_id: str, flag_id: str) -> SessionDictationState:
        state = self.get_or_create_state(session_id)
        updated = [d.model_copy(update={"resolved": True}) if d.flag_id == flag_id else d for d in state.us_discrepancies]
        state = state.model_copy(update={"us_discrepancies": updated})
        return self._recompute_derived(state)

    def ingest_prior_comparison_headers(
        self,
        *,
        session_id: str,
        headers: list[dict[str, str]],
        current_study_date: Optional[str] = None,
        current_exam_name: Optional[str] = None,
        primary_patient_hash: Optional[str] = None,
    ) -> SessionDictationState:
        """Ingest verbatim PACS viewport HUD headers (Exam Name + Date of Service) with zero auto-exclusions."""
        state = self.get_or_create_state(session_id)
        tpl = get_clinical_template(state.template_id)
        merged, warning, added = merge_pacs_prior_headers(
            existing=state.prior_comparisons,
            incoming_headers=headers,
            current_study_date=current_study_date,
            current_exam_name=current_exam_name or tpl.name,
            primary_patient_hash=primary_patient_hash,
            style_profile=state.style_profile,
        )
        utts = list(state.utterances)
        if added > 0 or warning:
            utts.append(
                TranscriptUtterance(
                    utterance_id=f"utt_prior_hdr_{now_ms()}",
                    text=warning if warning else f"Auto-populated {added} verbatim PACS comparison header(s)",
                    timestamp_ms=now_ms(),
                    source="pacs_prior_hud",
                    is_fast_command=True,
                    command_action="ingest_prior_headers",
                )
            )
        state = state.model_copy(
            update={
                "prior_comparisons": merged,
                "cross_patient_warning": warning,
                "utterances": utts,
            }
        )
        return self._recompute_derived(state)

    def toggle_prior_comparison(self, session_id: str, comparison_id: str, included: bool) -> SessionDictationState:
        state = self.get_or_create_state(session_id)
        updated = [
            c.model_copy(update={"included": included}) if c.comparison_id == comparison_id else c
            for c in state.prior_comparisons
        ]
        state = state.model_copy(update={"prior_comparisons": updated})
        return self._recompute_derived(state)
