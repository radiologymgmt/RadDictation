"""RadScribe Cloud Orchestrator FastAPI application (Stateless Cloud Run).

Enforces:
- Identity Platform / Firebase JWT auth + RBAC + scoped revocable device tokens
- Fail-closed Global AI Kill-Switch (ai_enabled && now < ai_enabled_until)
- Deterministic DICOM SR/GSPS ingestion + human-verified Gemini fallback
- Canonical unit-normalized longitudinal math & Non-SaMD transcription QA
- Append-only provenance audit logging
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field
from radscribe_schemas import (
    AuditLogEntry,
    CalibrationProfile,
    DemoCasePreset,
    DictationTranscriptEvent,
    LongitudinalDelta,
    MarkingEvent,
    ModalityConfig,
    PriorEventType,
    PriorMarkingRecord,
    QAConfig,
    QAEventType,
    QAFlagEvent,
    QAResolutionAction,
    ReportDocument,
    ReportTemplate,
    RuntimeFlags,
    Session,
    SuggestionRecord,
    UserProfile,
    UserRole,
    now_ms,
)

from .auth.security import (
    AuthenticatedPrincipal,
    exchange_pairing_token,
    issue_pairing_token,
    make_auth_dependency,
    require_roles,
)
from .config.ai_guard import RuntimeFlagsGuard
from .dictation.provider import (
    CloudSTTV2Provider,
    MockSTTProvider,
    TranscriptionProvider,
    transcribe_audio_gated,
)
from .math.longitudinal import compute_longitudinal_delta
from .priors.dicom_parser import parse_dicom_prior_bytes
from .priors.gemini_extractor import (
    GeminiClientAdapter,
    MockGeminiAdapter,
    VertexGeminiAdapter,
    extract_flattened_prior_image,
)
from .qa_engine.rules import check_unreferenced_calipers, evaluate_transcription_qa
from .sessions.binder import bind_transcript_to_calipers, enqueue_marking
from .settings import Settings, get_settings
from .store import GoogleFirestoreStateStore, InMemoryStateStore, StateStore


class RuntimeFlagsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ai_enabled: bool
    auto_shutoff_minutes: Optional[int] = Field(default=None, ge=5, le=480)
    active_modality: Optional[str] = None


class PairingCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: Optional[str] = None
    workstation_label: str = "Reading Room Workstation"
    ttl_minutes: int = Field(default=5, ge=1, le=30)


class PairingExchangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str


class SessionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    modality_id: str = "CT_CAP"
    template_id: str = "ct_cap_default"
    demo_case_id: Optional[str] = None
    prior_study_id: Optional[str] = None
    workstation_id: Optional[str] = None


class DicomPriorUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    study_id: str
    modality: str = "CT_CAP"
    dicom_b64: str
    source_artifact_uri: Optional[str] = None


class FlattenedPriorExtractRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    study_id: str
    fallback_study_date: str = "2025-06-14"
    modality: str = "CT_CAP"
    mime_type: str = "image/png"
    image_b64: str
    session_id: Optional[str] = None


class VerifyPriorRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_label: Optional[str] = None
    anatomy_section: Optional[str] = None
    raw_text_override: Optional[str] = None


class LongitudinalLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str
    current_marking_id: str
    prior_study_id: str
    prior_marking_id: str


class DictationAudioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str
    workstation_id: str = "web_mic"
    audio_b64: str
    sample_rate_hz: int = 16000


class DictationTranscriptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str
    workstation_id: str = "web_editor"
    text: str
    transcript_ts_ms: Optional[int] = None


class QAResolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resolution: QAResolutionAction


class SuggestionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: str = Field(default="workflow")
    title: str = Field(..., min_length=3, max_length=160)
    description: str = Field(..., min_length=5, max_length=4000)
    page_context: Optional[str] = Field(default=None, max_length=120)


def create_app(
    *,
    store: Optional[StateStore] = None,
    gemini_adapter: Optional[GeminiClientAdapter] = None,
    stt_provider: Optional[TranscriptionProvider] = None,
    settings: Optional[Settings] = None,
    guard: Optional[RuntimeFlagsGuard] = None,
) -> FastAPI:
    cfg = settings or get_settings()
    if store is None:
        if cfg.use_in_memory_store:
            store = InMemoryStateStore(load_seeds=True)
        else:
            store = GoogleFirestoreStateStore(project_id=cfg.gcp_project_id)

    ai_guard = guard or RuntimeFlagsGuard(store=store)
    if gemini_adapter is None:
        gemini_adapter = (
            MockGeminiAdapter()
            if cfg.use_mock_ai_adapters
            else VertexGeminiAdapter(project_id=cfg.gcp_project_id, location=cfg.gcp_region)
        )
    if stt_provider is None:
        stt_provider = (
            MockSTTProvider()
            if cfg.use_mock_ai_adapters
            else CloudSTTV2Provider(
                project_id=cfg.gcp_project_id,
                location=cfg.stt_v2_location,
                model=cfg.stt_v2_model,
            )
        )

    app = FastAPI(
        title="RadScribe Cloud Orchestrator",
        version="2.0.0",
        description="Strictly Non-SaMD Radiology Workflow & Transcription Orchestrator",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    auth_dep = make_auth_dependency(lambda: store, lambda: cfg)
    admin_only = require_roles(auth_dep, [UserRole.SUPER_ADMIN, UserRole.DEMO_PRESENTER])
    curator_or_admin = require_roles(
        auth_dep, [UserRole.SUPER_ADMIN, UserRole.DEMO_PRESENTER, UserRole.DATASET_CURATOR]
    )
    any_clinician = require_roles(
        auth_dep,
        [UserRole.SUPER_ADMIN, UserRole.DEMO_PRESENTER, UserRole.RADIOLOGIST, UserRole.DATASET_CURATOR],
    )

    def _audit(
        principal: AuthenticatedPrincipal,
        action: str,
        session_id: Optional[str] = None,
        details: Optional[dict[str, Any]] = None,
    ) -> None:
        decision = ai_guard.evaluate()
        store.append_audit_log(
            AuditLogEntry(
                timestamp=datetime.now(timezone.utc),
                actor_user_id=principal.user_id,
                actor_roles=list(principal.roles),
                action=action,
                session_id=session_id,
                workstation_id=principal.workstation_id,
                ai_enabled_at_event=decision.allowed,
                details=details or {},
            )
        )

    @app.get("/health")
    def health() -> dict[str, Any]:
        decision = ai_guard.evaluate()
        return {
            "status": "ok",
            "service": "cloud-orchestrator",
            "version": "2.0.0",
            "non_samd_mode": True,
            "ai_effective_enabled": decision.allowed,
            "ai_reason": decision.reason,
            "ai_remaining_seconds": decision.remaining_seconds,
        }

    # --- Runtime Flags / Global AI Kill-Switch ---
    @app.get("/api/v1/runtime-flags")
    def get_runtime_flags(principal: AuthenticatedPrincipal = Depends(any_clinician)) -> dict[str, Any]:
        decision = ai_guard.evaluate()
        return {
            "flags": decision.flags.model_dump(mode="json"),
            "effective_enabled": decision.allowed,
            "reason": decision.reason,
            "remaining_seconds": decision.remaining_seconds,
        }

    @app.put("/api/v1/runtime-flags")
    def update_runtime_flags(
        payload: RuntimeFlagsUpdateRequest,
        principal: AuthenticatedPrincipal = Depends(admin_only),
    ) -> dict[str, Any]:
        updated = ai_guard.update_flags(
            ai_enabled=payload.ai_enabled,
            auto_shutoff_minutes=payload.auto_shutoff_minutes,
            active_modality=payload.active_modality,
            actor_user_id=principal.user_id,
            actor_roles=list(principal.roles),
        )
        decision = ai_guard.evaluate(force_refresh=True)
        return {
            "flags": updated.model_dump(mode="json"),
            "effective_enabled": decision.allowed,
            "reason": decision.reason,
            "remaining_seconds": decision.remaining_seconds,
        }

    @app.post("/api/v1/runtime-flags/expire-check")
    def expire_stale_flags(principal: AuthenticatedPrincipal = Depends(admin_only)) -> dict[str, Any]:
        expired = ai_guard.expire_if_stale()
        return {"expired_and_reset": expired}

    # --- Users, RBAC & Workstation Pairing ---
    @app.get("/api/v1/users")
    def list_users(principal: AuthenticatedPrincipal = Depends(admin_only)) -> list[dict[str, Any]]:
        return [u.model_dump(mode="json") for u in store.list_users()]

    @app.post("/api/v1/users")
    def upsert_user(user: UserProfile, principal: AuthenticatedPrincipal = Depends(admin_only)) -> dict[str, Any]:
        saved = store.upsert_user(user)
        _audit(principal, "user.upserted", details={"target_user_id": user.user_id, "roles": [r.value for r in user.roles]})
        return saved.model_dump(mode="json")

    @app.post("/api/v1/pairing/tokens")
    def create_pairing_code(
        payload: PairingCreateRequest,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        target_uid = payload.user_id or principal.user_id
        token = issue_pairing_token(
            store=store,
            user_id=target_uid,
            workstation_label=payload.workstation_label,
            ttl_minutes=payload.ttl_minutes,
        )
        _audit(principal, "workstation.pairing_issued", details={"code": token.code, "target_user_id": target_uid})
        return token.model_dump(mode="json")

    @app.post("/api/v1/pairing/exchange")
    def exchange_pairing_code(payload: PairingExchangeRequest) -> dict[str, str]:
        return exchange_pairing_token(store=store, code=payload.code, secret=cfg.device_token_secret)

    @app.get("/api/v1/pairing/devices")
    def list_devices(principal: AuthenticatedPrincipal = Depends(admin_only)) -> list[dict[str, Any]]:
        return store.list_paired_devices()

    @app.post("/api/v1/pairing/devices/{workstation_id}/revoke")
    def revoke_device(
        workstation_id: str,
        principal: AuthenticatedPrincipal = Depends(admin_only),
    ) -> dict[str, Any]:
        rec = store.get_paired_device(workstation_id)
        if not rec:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paired device not found")
        rec = {**rec, "revoked": True, "revoked_at": datetime.now(timezone.utc).isoformat()}
        store.save_paired_device(workstation_id, rec)
        _audit(principal, "workstation.device_revoked", details={"workstation_id": workstation_id})
        return rec

    # --- Sessions & Live Markings ---
    @app.post("/api/v1/sessions")
    def create_session(
        payload: SessionCreateRequest,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        now_utc = datetime.now(timezone.utc)
        session = Session(
            radiologist_user_id=principal.user_id,
            workstation_id=payload.workstation_id or principal.workstation_id,
            modality_id=payload.modality_id,
            template_id=payload.template_id,
            demo_case_id=payload.demo_case_id,
            prior_study_id=payload.prior_study_id,
            created_at=now_utc,
            updated_at=now_utc,
        )
        store.upsert_session(session)
        _audit(principal, "session.created", session_id=session.session_id, details={"modality_id": session.modality_id})
        return session.model_dump(mode="json")

    @app.get("/api/v1/sessions")
    def list_sessions(principal: AuthenticatedPrincipal = Depends(any_clinician)) -> list[dict[str, Any]]:
        return [s.model_dump(mode="json") for s in store.list_sessions()]

    @app.get("/api/v1/sessions/{session_id}")
    def get_session(session_id: str, principal: AuthenticatedPrincipal = Depends(any_clinician)) -> dict[str, Any]:
        sess = store.get_session(session_id)
        if not sess:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
        return {
            "session": sess.model_dump(mode="json"),
            "markings": [m.model_dump(mode="json") for m in store.list_markings(session_id)],
            "qa_flags": [f.model_dump(mode="json") for f in store.list_qa_flags(session_id)],
            "report": (r.model_dump(mode="json") if (r := store.get_report(session_id)) else None),
        }

    @app.post("/api/v1/sessions/{session_id}/markings")
    def ingest_marking(
        session_id: str,
        event: MarkingEvent,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        sess = store.get_session(session_id)
        if not sess:
            sess = store.upsert_session(
                Session(
                    session_id=session_id,
                    radiologist_user_id=principal.user_id,
                    workstation_id=event.workstation_id,
                    created_at=datetime.now(timezone.utc),
                )
            )
        stamped = event.model_copy(update={"session_id": session_id, "server_ts_ms": now_ms()})
        store.upsert_marking(stamped)
        updated_sess = enqueue_marking(store, sess, stamped)
        _audit(
            principal,
            f"marking.{stamped.event_type.value.split('.')[-1]}",
            session_id=session_id,
            details={
                "marking_id": stamped.marking_id,
                "raw_ocr": stamped.measurement.raw_text if stamped.measurement else None,
                "series": stamped.hud.series_number,
                "image": stamped.hud.image_number,
                "ocr_latency_ms": stamped.ocr_latency_ms,
            },
        )
        return {
            "marking": stamped.model_dump(mode="json"),
            "unlinked_queue_size": len(updated_sess.unlinked_marking_queue),
        }

    @app.post("/api/v1/sessions/{session_id}/markings/{marking_id}/cite")
    def mark_caliper_cited(
        session_id: str,
        marking_id: str,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        m = store.get_marking(session_id, marking_id)
        if not m:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Marking not found")
        updated = store.upsert_marking(m.model_copy(update={"cited_in_report": True}))
        sess = store.get_session(session_id)
        if sess:
            q = [x for x in sess.unlinked_marking_queue if x != marking_id]
            store.upsert_session(sess.model_copy(update={"unlinked_marking_queue": q}))
        return updated.model_dump(mode="json")

    # --- Priors Ingestion (Deterministic DICOM SR/GSPS + Gated Gemini Fallback) & Verification Gate ---
    @app.get("/api/v1/priors")
    def list_priors(
        study_id: Optional[str] = None,
        verified_only: bool = False,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> list[dict[str, Any]]:
        items = store.list_prior_markings(study_id=study_id)
        if verified_only:
            items = [p for p in items if p.verified]
        return [p.model_dump(mode="json") for p in items]

    @app.post("/api/v1/priors/ingest/dicom")
    def ingest_dicom_prior(
        payload: DicomPriorUploadRequest,
        principal: AuthenticatedPrincipal = Depends(curator_or_admin),
    ) -> dict[str, Any]:
        raw_bytes = base64.b64decode(payload.dicom_b64)
        records = parse_dicom_prior_bytes(
            dicom_bytes=raw_bytes,
            study_id=payload.study_id,
            modality=payload.modality,
            source_artifact_uri=payload.source_artifact_uri,
        )
        for rec in records:
            store.upsert_prior_marking(rec)
        _audit(
            principal,
            "prior.dicom_ingested",
            details={"study_id": payload.study_id, "count": len(records)},
        )
        return {
            "mode": "deterministic_dicom_zero_cost",
            "records": [r.model_dump(mode="json") for r in records],
        }

    @app.post("/api/v1/priors/extract/flattened-image")
    def extract_prior_flattened_image(
        payload: FlattenedPriorExtractRequest,
        principal: AuthenticatedPrincipal = Depends(curator_or_admin),
    ) -> dict[str, Any]:
        result = extract_flattened_prior_image(
            image_b64=payload.image_b64,
            mime_type=payload.mime_type,
            study_id=payload.study_id,
            fallback_study_date=payload.fallback_study_date,
            modality=payload.modality,
            guard=ai_guard,
            store=store,
            adapter=gemini_adapter,
            model_name=cfg.vertex_ai_model,
            session_id=payload.session_id,
        )
        _audit(
            principal,
            "prior.flattened_extraction_attempted",
            session_id=payload.session_id,
            details={"mode": result.mode, "reason": result.reason, "count": len(result.records)},
        )
        return {
            "mode": result.mode,
            "reason": result.reason,
            "records": [r.model_dump(mode="json") for r in result.records],
        }

    @app.post("/api/v1/priors/{study_id}/{prior_marking_id}/verify")
    def verify_prior_marking(
        study_id: str,
        prior_marking_id: str,
        payload: VerifyPriorRequest,
        principal: AuthenticatedPrincipal = Depends(curator_or_admin),
    ) -> dict[str, Any]:
        rec = store.get_prior_marking(study_id, prior_marking_id)
        if not rec:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prior marking not found")
        updates: dict[str, Any] = {
            "event_type": PriorEventType.VERIFIED,
            "verified": True,
            "verified_by": principal.user_id,
            "verified_at": datetime.now(timezone.utc),
        }
        if payload.user_label is not None:
            updates["user_label"] = payload.user_label
        if payload.anatomy_section is not None:
            updates["anatomy_section"] = payload.anatomy_section
        if payload.raw_text_override is not None:
            from .math.longitudinal import parse_measurement_text

            updates["measurement"] = parse_measurement_text(payload.raw_text_override, confidence=1.0)
        verified_rec = store.upsert_prior_marking(rec.model_copy(update=updates))
        _audit(
            principal,
            "prior.verified",
            details={"study_id": study_id, "prior_marking_id": prior_marking_id},
        )
        return verified_rec.model_dump(mode="json")

    # --- Longitudinal Delta Linking ---
    @app.post("/api/v1/longitudinal/link")
    def link_prior_marking(
        payload: LongitudinalLinkRequest,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        current = store.get_marking(payload.session_id, payload.current_marking_id)
        if not current:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Current marking not found")
        prior = store.get_prior_marking(payload.prior_study_id, payload.prior_marking_id)
        if not prior:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prior marking not found")
        if not prior.verified:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Prior marking must be verified by a human curator/clinician before linking (Non-SaMD gate).",
            )
        user = store.get_user(principal.user_id)
        prefs = user.preferences if user else None
        delta: LongitudinalDelta = compute_longitudinal_delta(current=current, prior=prior, prefs=prefs)
        store.upsert_marking(current.model_copy(update={"linked_prior_id": prior.prior_marking_id, "cited_in_report": True}))
        _audit(
            principal,
            "prior.linked",
            session_id=payload.session_id,
            details={"current_marking_id": current.marking_id, "prior_marking_id": prior.prior_marking_id, "citation": delta.formatted_citation},
        )
        return delta.model_dump(mode="json")

    # --- Dictation (Gated STT V2 + Bidirectional Voice-to-Caliper Binding + QA) ---
    @app.post("/api/v1/dictation/transcribe")
    def transcribe_dictation_audio(
        payload: DictationAudioRequest,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        result = transcribe_audio_gated(
            audio_b64=payload.audio_b64,
            sample_rate_hz=payload.sample_rate_hz,
            guard=ai_guard,
            store=store,
            provider=stt_provider,
            model_name=cfg.stt_v2_model,
            session_id=payload.session_id,
            provider_label="mock_stt" if cfg.use_mock_ai_adapters else "cloud_stt_v2",
        )
        _audit(
            principal,
            "dictation.audio_processed",
            session_id=payload.session_id,
            details={"mode": result.mode, "reason": result.reason, "duration_sec": result.audio_duration_sec},
        )
        return {
            "mode": result.mode,
            "reason": result.reason,
            "transcript": result.transcript,
            "provider": result.provider,
            "audio_duration_sec": result.audio_duration_sec,
        }

    @app.post("/api/v1/dictation/bind-and-qa")
    def bind_dictation_and_run_qa(
        payload: DictationTranscriptRequest,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        sess = store.get_session(payload.session_id)
        if not sess:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
        qa_cfg = store.get_qa_config()
        ts = payload.transcript_ts_ms or now_ms()
        outcome = bind_transcript_to_calipers(
            store=store,
            session=sess,
            transcript_text=payload.text,
            transcript_ts_ms=ts,
            qa_config=qa_cfg,
        )
        raised_flags: list[QAFlagEvent] = []
        for idx, mid in enumerate(outcome.bound_marking_ids):
            marking = store.get_marking(payload.session_id, mid)
            if marking:
                flags = evaluate_transcription_qa(
                    dictated_text=payload.text,
                    marking=marking,
                    qa_config=qa_cfg,
                    sequence_num=idx,
                )
                for f in flags:
                    store.upsert_qa_flag(f)
                    raised_flags.append(f)

        transcript_event = DictationTranscriptEvent(
            session_id=payload.session_id,
            workstation_id=payload.workstation_id,
            sequence_num=0,
            text=payload.text,
            bound_marking_ids=outcome.bound_marking_ids,
            requires_disambiguation=outcome.requires_disambiguation,
            candidate_marking_ids=outcome.candidate_marking_ids,
        )
        _audit(
            principal,
            "dictation.bound",
            session_id=payload.session_id,
            details={
                "reason": outcome.reason,
                "bound_marking_ids": outcome.bound_marking_ids,
                "qa_flags_raised": len(raised_flags),
            },
        )
        return {
            "transcript_event": transcript_event.model_dump(mode="json"),
            "binding_reason": outcome.reason,
            "qa_flags": [f.model_dump(mode="json") for f in raised_flags],
        }

    # --- QA Config, Pre-Signoff Check & Flag Resolution ---
    @app.get("/api/v1/qa/config")
    def get_qa_config(principal: AuthenticatedPrincipal = Depends(any_clinician)) -> dict[str, Any]:
        return store.get_qa_config().model_dump(mode="json")

    @app.put("/api/v1/qa/config")
    def update_qa_config(cfg_in: QAConfig, principal: AuthenticatedPrincipal = Depends(admin_only)) -> dict[str, Any]:
        saved = store.set_qa_config(cfg_in)
        _audit(principal, "qa.config_updated", details=saved.model_dump(mode="json"))
        return saved.model_dump(mode="json")

    @app.post("/api/v1/sessions/{session_id}/qa/pre-signoff")
    def run_pre_signoff_qa(
        session_id: str,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        markings = store.list_markings(session_id)
        qa_cfg = store.get_qa_config()
        flags = check_unreferenced_calipers(session_id=session_id, markings=markings, qa_config=qa_cfg)
        for f in flags:
            store.upsert_qa_flag(f)
        return {"unreferenced_flags": [f.model_dump(mode="json") for f in flags]}

    @app.post("/api/v1/sessions/{session_id}/qa/{flag_id}/resolve")
    def resolve_qa_flag(
        session_id: str,
        flag_id: str,
        payload: QAResolveRequest,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        flags = {f.flag_id: f for f in store.list_qa_flags(session_id)}
        flag = flags.get(flag_id)
        if not flag:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="QA flag not found")
        resolved = store.upsert_qa_flag(
            flag.model_copy(
                update={
                    "event_type": QAEventType.RESOLVED,
                    "resolution": payload.resolution,
                    "resolved_by": principal.user_id,
                    "resolved_at": datetime.now(timezone.utc),
                }
            )
        )
        _audit(
            principal,
            "qa.resolved",
            session_id=session_id,
            details={"flag_id": flag_id, "resolution": payload.resolution.value},
        )
        return resolved.model_dump(mode="json")

    # --- Reports, Templates, Modalities, Calibrations, Demo Cases, Audit & Spend Telemetry ---
    @app.put("/api/v1/sessions/{session_id}/report")
    def save_report(
        session_id: str,
        report: ReportDocument,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        saved = store.upsert_report(
            report.model_copy(update={"session_id": session_id, "updated_at": datetime.now(timezone.utc)})
        )
        _audit(
            principal,
            "report.signed_off" if saved.signed_off else "report.saved",
            session_id=session_id,
            details={"token_count": len(saved.tokens), "signed_off": saved.signed_off},
        )
        return saved.model_dump(mode="json")

    @app.get("/api/v1/templates")
    def list_templates(principal: AuthenticatedPrincipal = Depends(any_clinician)) -> list[dict[str, Any]]:
        return [t.model_dump(mode="json") for t in store.list_templates()]

    @app.post("/api/v1/templates")
    def upsert_template(tpl: ReportTemplate, principal: AuthenticatedPrincipal = Depends(admin_only)) -> dict[str, Any]:
        saved = store.upsert_template(tpl)
        _audit(principal, "template.upserted", details={"template_id": tpl.template_id})
        return saved.model_dump(mode="json")

    @app.get("/api/v1/modalities")
    def list_modalities(principal: AuthenticatedPrincipal = Depends(any_clinician)) -> list[dict[str, Any]]:
        return [m.model_dump(mode="json") for m in store.list_modalities()]

    @app.post("/api/v1/modalities")
    def upsert_modality(mod: ModalityConfig, principal: AuthenticatedPrincipal = Depends(admin_only)) -> dict[str, Any]:
        saved = store.upsert_modality(mod)
        _audit(principal, "modality.upserted", details={"modality_id": mod.modality_id})
        return saved.model_dump(mode="json")

    @app.get("/api/v1/calibrations")
    def list_calibrations(principal: AuthenticatedPrincipal = Depends(any_clinician)) -> list[dict[str, Any]]:
        return [c.model_dump(mode="json") for c in store.list_calibrations()]

    @app.post("/api/v1/calibrations")
    def upsert_calibration(
        cal: CalibrationProfile,
        principal: AuthenticatedPrincipal = Depends(admin_only),
    ) -> dict[str, Any]:
        saved = store.upsert_calibration(cal)
        _audit(principal, "calibration.upserted", details={"profile_id": cal.profile_id})
        return saved.model_dump(mode="json")

    @app.get("/api/v1/demo-cases")
    def list_demo_cases(principal: AuthenticatedPrincipal = Depends(any_clinician)) -> list[dict[str, Any]]:
        return [c.model_dump(mode="json") for c in store.list_demo_cases()]

    @app.post("/api/v1/demo-cases")
    def upsert_demo_case(
        case: DemoCasePreset,
        principal: AuthenticatedPrincipal = Depends(curator_or_admin),
    ) -> dict[str, Any]:
        saved = store.upsert_demo_case(case)
        for pm in case.prior_markings:
            store.upsert_prior_marking(pm)
        _audit(principal, "demo_case.upserted", details={"case_id": case.case_id})
        return saved.model_dump(mode="json")

    @app.get("/api/v1/audit-logs")
    def get_audit_logs(
        limit: int = 200,
        principal: AuthenticatedPrincipal = Depends(admin_only),
    ) -> list[dict[str, Any]]:
        return [e.model_dump(mode="json") for e in store.list_audit_logs(limit=limit)]

    @app.get("/api/v1/telemetry/spend")
    def get_spend_telemetry(principal: AuthenticatedPrincipal = Depends(any_clinician)) -> dict[str, Any]:
        events = store.list_usage()
        gemini_in = sum(e.input_tokens for e in events if e.provider == "vertex_gemini")
        gemini_out = sum(e.output_tokens for e in events if e.provider == "vertex_gemini")
        stt_sec = sum(e.audio_seconds for e in events if e.provider == "cloud_stt_v2")
        total_usd = round(sum(e.estimated_cost_usd for e in events), 6)
        return {
            "gemini_input_tokens": gemini_in,
            "gemini_output_tokens": gemini_out,
            "stt_audio_minutes": round(stt_sec / 60.0, 2),
            "estimated_total_usd": total_usd,
            "event_count": len(events),
        }

    # --- Help & Suggestions Feedback Box ---
    @app.get("/api/v1/suggestions")
    def list_suggestions(
        limit: int = 100,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> list[dict[str, Any]]:
        return [s.model_dump(mode="json") for s in store.list_suggestions(limit=limit)]

    @app.post("/api/v1/suggestions")
    def create_suggestion(
        payload: SuggestionCreateRequest,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        record = SuggestionRecord(
            category=payload.category,  # type: ignore[arg-type]
            title=payload.title.strip(),
            description=payload.description.strip(),
            submitted_by=principal.user_id,
            page_context=payload.page_context,
            status="submitted",
            created_at=datetime.now(timezone.utc),
        )
        saved = store.create_suggestion(record)
        _audit(
            principal,
            "suggestion.submitted",
            details={"suggestion_id": saved.suggestion_id, "category": saved.category, "title": saved.title},
        )
        return saved.model_dump(mode="json")

    return app


app = create_app()
