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
import json
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field
from radscribe_schemas import (
    AuditLogEntry,
    CalibrationProfile,
    ClinicalVoiceMacro,
    DeltaOp,
    DemoCasePreset,
    DictationTranscriptEvent,
    ExamScheduleItem,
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
    StyleProfile,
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
from .clinical.delta_router import extract_style_profile_from_scrubbed
from .clinical.interop import (
    deidentify_prior_reports_in_memory,
    serialize_fhir_diagnostic_report,
    serialize_hl7_oru_r01,
)
from .clinical.learning_engine import (
    build_deidentified_report_diff,
    resolve_rule_proposal,
    run_cadence_diff_review,
)
from .clinical.session_engine import DictationSessionEngine
from .clinical.templates import CLINICAL_TEMPLATES, get_clinical_template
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
    cds_assist_enabled: Optional[bool] = None
    active_modality: Optional[str] = None


class TemplateRemapRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sessionId: str
    targetTemplateId: str


class ProfilerDeidentifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rawText: str


class ProfilerExtractRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    radiologistName: str = "Attending Radiologist"
    modality: str = "ALL"
    scrubbedReports: list[str] = Field(default_factory=list)


class InteropExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sessionId: str
    accessionNumber: Optional[str] = None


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


class USMeasurementsIngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    raw_text: str = Field(..., min_length=1)
    source: str = Field(default="ge_logiq_e10_ocr")
    ocr_latency_ms: float = Field(default=0.0, ge=0.0)


class PriorHeadersIngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    headers: list[dict[str, str]] = Field(default_factory=list)
    current_study_date: Optional[str] = None
    current_exam_name: Optional[str] = None
    primary_patient_hash: Optional[str] = None


class ReportDiffCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str
    radiologist_id: Optional[str] = None
    template_id: str
    modality: str = "US"
    initial_fields: dict[str, str] = Field(default_factory=dict)
    final_fields: dict[str, str] = Field(default_factory=dict)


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
        version="3.0.0",
        description="Unified Clinical Dictation, Dual-Monitor PACS Scribe & Interoperability Orchestrator",
    )
    dictation_engine = DictationSessionEngine(
        store=store,
        ai_guard=ai_guard,
        stt_provider=stt_provider,
        settings=cfg,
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
            cds_assist_enabled=payload.cds_assist_enabled,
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
    @app.get("/api/v1/me")
    def get_current_user(principal: AuthenticatedPrincipal = Depends(any_clinician)) -> dict[str, Any]:
        profile = store.get_user(principal.user_id)
        display_name = principal.display_name or (profile.display_name if profile else principal.user_id)
        roles = [r.value for r in principal.roles]
        return {
            "user_id": principal.user_id,
            "email": principal.email,
            "display_name": display_name,
            "roles": roles,
            "is_admin": UserRole.SUPER_ADMIN in principal.roles or UserRole.DEMO_PRESENTER in principal.roles,
            "auth_source": principal.auth_source,
        }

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

    @app.get("/api/v1/agent/installer/windows", response_class=PlainTextResponse)
    def download_windows_agent_installer(
        workstation_label: str = "Reading Room Workstation",
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> PlainTextResponse:
        """Option 2: 1-click pre-paired per-user Windows Local OCR Agent installer (no Admin UAC required)."""
        token = issue_pairing_token(
            store=store,
            user_id=principal.user_id,
            workstation_label=workstation_label,
            ttl_minutes=15,
        )
        _audit(
            principal,
            "workstation.installer_downloaded",
            details={"code": token.code, "workstation_label": workstation_label},
        )
        script = "\r\n".join(
            [
                "@echo off",
                "setlocal enabledelayedexpansion",
                "title RadDictation Local OCR Agent Installer (Per-User, Zero Admin)",
                "echo =====================================================================",
                "echo  RadDictation by RadManagement LLC - Local PACS OCR Agent Installer",
                "echo  Installs locally to %%LOCALAPPDATA%%\\RadDictationAgent (No Admin UAC)",
                "echo =====================================================================",
                "set INSTALL_DIR=%LOCALAPPDATA%\\RadDictationAgent",
                "if not exist \"%INSTALL_DIR%\" mkdir \"%INSTALL_DIR%\"",
                f"echo AGENT_PAIRING_CODE={token.code}> \"%INSTALL_DIR%\\agent.env\"",
                "echo AGENT_WS_HOST=127.0.0.1>> \"%INSTALL_DIR%\\agent.env\"",
                "echo AGENT_WS_PORT=8765>> \"%INSTALL_DIR%\\agent.env\"",
                f"echo AGENT_WORKSTATION_LABEL={workstation_label}>> \"%INSTALL_DIR%\\agent.env\"",
                "echo.",
                "echo [1/3] Checking local Python runtime...",
                "where python >nul 2>&1 || (",
                "  echo Python 3.11+ not found. Please install Python or use the clinic IT EXE package.",
                "  pause",
                "  exit /b 1",
                ")",
                "echo [2/3] Creating isolated virtual environment and installing RapidOCR ONNX...",
                "if not exist \"%INSTALL_DIR%\\.venv\" python -m venv \"%INSTALL_DIR%\\.venv\"",
                "\"%INSTALL_DIR%\\.venv\\Scripts\\python.exe\" -m pip install --quiet --upgrade pip rapidocr-onnxruntime pillow numpy websockets pydantic",
                "echo [3/3] Configuration saved with 15-minute pairing token %token%.",
                f"echo Pairing Code: {token.code}",
                "echo To enable auto-start on login, copy start_agent.cmd into shell:startup.",
                "echo Ready! Click 'Agent' in RadDictation to connect ws://127.0.0.1:8765/ws.",
                "pause",
            ]
        )
        return PlainTextResponse(
            content=script,
            media_type="application/octet-stream",
            headers={"Content-Disposition": 'attachment; filename="RadDictation-OCR-Agent-Install.cmd"'},
        )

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
            now_utc = datetime.now(timezone.utc)
            sess = store.upsert_session(
                Session(
                    session_id=session_id,
                    radiologist_user_id=principal.user_id,
                    workstation_id=principal.workstation_id,
                    created_at=now_utc,
                    updated_at=now_utc,
                )
            )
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

    # --- Unified Structured Dictation, Profiler, Macros & Interop (v3.0) ---
    @app.get("/api/v1/clinical/templates")
    def list_clinical_templates(principal: AuthenticatedPrincipal = Depends(any_clinician)) -> list[dict[str, Any]]:
        return [
            {
                "template_id": t.template_id,
                "name": t.name,
                "modality": t.modality,
                "loinc_code": t.loinc_code,
                "indication_default": t.indication_default,
                "technique_default": t.technique_default,
                "fields": [
                    {
                        "field_id": f.field_id,
                        "label": f.label,
                        "default_normal": f.default_normal,
                        "anatomy_side": f.anatomy_side.value,
                    }
                    for f in t.fields
                ],
            }
            for t in CLINICAL_TEMPLATES
        ]

    @app.post("/api/v1/dictation/remap")
    def preview_template_remap(
        payload: TemplateRemapRequest,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        ops, latency_ms = dictation_engine.preview_template_remap(payload.sessionId, payload.targetTemplateId)
        return {"ops": [o.model_dump(mode="json") for o in ops], "latencyMs": latency_ms}

    @app.get("/api/v1/macros")
    def list_voice_macros(principal: AuthenticatedPrincipal = Depends(any_clinician)) -> list[dict[str, Any]]:
        return [m.model_dump(mode="json") for m in store.list_voice_macros()]

    @app.post("/api/v1/macros")
    def upsert_voice_macro(
        macro: ClinicalVoiceMacro,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        saved = store.upsert_voice_macro(macro)
        _audit(principal, "macro.upserted", details={"macro_id": saved.macro_id, "trigger": saved.trigger_phrase})
        return saved.model_dump(mode="json")

    @app.get("/api/v1/style-profiles")
    def list_style_profiles(principal: AuthenticatedPrincipal = Depends(any_clinician)) -> list[dict[str, Any]]:
        return [p.model_dump(mode="json") for p in store.list_style_profiles()]

    @app.post("/api/v1/profiler/deidentify")
    def profiler_deidentify(
        payload: ProfilerDeidentifyRequest,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        res = deidentify_prior_reports_in_memory(
            raw_text=payload.rawText,
            gcp_project_id=cfg.gcp_project_id,
            gcp_region=cfg.gcp_region,
            use_cloud_dlp=cfg.enable_cloud_dlp and not cfg.use_mock_ai_adapters,
        )
        _audit(
            principal,
            "profiler.deidentified",
            details={"doc_count": res["original_count"], "provider": res["provider"]},
        )
        return res

    @app.post("/api/v1/profiler/extract")
    def profiler_extract(
        payload: ProfilerExtractRequest,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        profile, latency_ms, model_used = extract_style_profile_from_scrubbed(
            radiologist_name=payload.radiologistName,
            modality=payload.modality,
            scrubbed_reports=payload.scrubbedReports,
            guard=ai_guard,
            store=store,
            project_id=cfg.gcp_project_id,
            region=cfg.gcp_region,
            primary_model=cfg.vertex_ai_model,
            fallback_model=cfg.vertex_fallback_model,
            use_mock=cfg.use_mock_ai_adapters,
        )
        store.upsert_style_profile(profile)
        _audit(
            principal,
            "profiler.extracted",
            details={"profile_id": profile.profile_id, "model_used": model_used, "latency_ms": latency_ms},
        )
        return {"profile": profile.model_dump(mode="json"), "latencyMs": latency_ms, "modelUsed": model_used}

    @app.post("/api/v1/export/hl7")
    def export_hl7_oru(
        payload: InteropExportRequest,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        state = dictation_engine.get_or_create_state(payload.sessionId)
        tpl = get_clinical_template(state.template_id)
        hl7 = serialize_hl7_oru_r01(
            template=tpl,
            fields=state.fields,
            style_profile=state.style_profile,
            patient_context=state.patient_context,
            critical_comms=state.critical_comms,
            accession_override=payload.accessionNumber,
            prior_comparisons=state.prior_comparisons,
        )
        _audit(principal, "interop.hl7_exported", session_id=payload.sessionId, details={"template_id": tpl.template_id})
        return {"hl7": hl7}

    @app.post("/api/v1/export/fhir")
    def export_fhir_report(
        payload: InteropExportRequest,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        state = dictation_engine.get_or_create_state(payload.sessionId)
        tpl = get_clinical_template(state.template_id)
        fhir = serialize_fhir_diagnostic_report(
            template=tpl,
            fields=state.fields,
            style_profile=state.style_profile,
            patient_context=state.patient_context,
            critical_comms=state.critical_comms,
            prior_comparisons=state.prior_comparisons,
        )
        _audit(principal, "interop.fhir_exported", session_id=payload.sessionId, details={"template_id": tpl.template_id})
        return {"fhir": fhir}

    # --- GE LOGIQ E10 Ultrasound Measurements, Verbatim Prior Headers & Cadence Learning ---
    @app.post("/api/v1/sessions/{session_id}/us-measurements")
    def ingest_session_us_measurements(
        session_id: str,
        payload: USMeasurementsIngestRequest,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        state = dictation_engine.ingest_us_measurements(
            session_id=session_id,
            raw_text=payload.raw_text,
            source=payload.source,
            ocr_latency_ms=payload.ocr_latency_ms,
        )
        _audit(
            principal,
            "us.measurements_imported",
            session_id=session_id,
            details={"source": payload.source, "count": len(state.us_measurements), "pages": state.us_pages_captured},
        )
        return dictation_engine.serialize_sync_payload(state)

    @app.post("/api/v1/sessions/{session_id}/prior-headers")
    def ingest_session_prior_headers(
        session_id: str,
        payload: PriorHeadersIngestRequest,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        state = dictation_engine.ingest_prior_comparison_headers(
            session_id=session_id,
            headers=payload.headers,
            current_study_date=payload.current_study_date,
            current_exam_name=payload.current_exam_name,
            primary_patient_hash=payload.primary_patient_hash,
        )
        _audit(
            principal,
            "prior.headers_imported",
            session_id=session_id,
            details={"count": len(state.prior_comparisons), "cross_patient_warning": state.cross_patient_warning},
        )
        return dictation_engine.serialize_sync_payload(state)

    @app.post("/api/v1/learning/diffs")
    def record_signoff_diff(
        payload: ReportDiffCreateRequest,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        rad_id = payload.radiologist_id or principal.user_id
        diff = build_deidentified_report_diff(
            session_id=payload.session_id,
            radiologist_id=rad_id,
            template_id=payload.template_id,
            modality=payload.modality,
            initial_fields=payload.initial_fields,
            final_fields=payload.final_fields,
        )
        if diff is None:
            return {"recorded": False, "diff": None}
        store.save_report_diff(diff)
        _audit(
            principal,
            "learning.diff_recorded",
            session_id=payload.session_id,
            details={"diff_id": diff.diff_id, "field_count": len(diff.field_diffs), "template_id": payload.template_id},
        )
        return {"recorded": True, "diff": diff.model_dump(mode="json")}

    @app.get("/api/v1/learning/diffs")
    def list_signoff_diffs(
        limit: int = 100,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> list[dict[str, Any]]:
        return [d.model_dump(mode="json") for d in store.list_report_diffs(limit=limit)]

    @app.post("/api/v1/learning/review/{cadence}")
    def trigger_cadence_review(
        cadence: str,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        if cadence not in ("weekly", "monthly", "quarterly"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="cadence must be weekly, monthly, or quarterly")
        created = run_cadence_diff_review(store=store, cadence=cadence)  # type: ignore[arg-type]
        _audit(principal, f"learning.review_{cadence}", details={"proposals_created": len(created)})
        return {"cadence": cadence, "created": [p.model_dump(mode="json") for p in created]}

    @app.get("/api/v1/learning/proposals")
    def list_learning_proposals(
        limit: int = 100,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> list[dict[str, Any]]:
        return [p.model_dump(mode="json") for p in store.list_rule_proposals(limit=limit)]

    @app.post("/api/v1/learning/proposals/{proposal_id}/{action}")
    def resolve_learning_proposal(
        proposal_id: str,
        action: str,
        principal: AuthenticatedPrincipal = Depends(any_clinician),
    ) -> dict[str, Any]:
        if action not in ("approve", "dismiss", "rollback"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="action must be approve, dismiss, or rollback")
        updated = resolve_rule_proposal(
            store=store,
            proposal_id=proposal_id,
            action=action,  # type: ignore[arg-type]
            actor_user_id=principal.user_id,
        )
        if updated is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule proposal not found")
        _audit(
            principal,
            f"learning.proposal_{action}",
            details={"proposal_id": proposal_id, "scope": updated.scope, "cadence": updated.cadence},
        )
        return updated.model_dump(mode="json")

    @app.websocket("/ws/dictation")
    async def dictation_websocket(websocket: WebSocket) -> None:
        await websocket.accept()
        active_session_id = "demo_session_01"
        pcm_buffer = bytearray()

        try:
            while True:
                msg = await websocket.receive()
                if msg.get("type") == "websocket.disconnect":
                    break

                if msg.get("bytes") is not None:
                    chunk = msg["bytes"]
                    # Strip 4-byte uint32 little-endian sequence prefix if present (from pcmCapture client)
                    if len(chunk) > 4 and len(chunk) % 2 == 0:
                        pcm_buffer.extend(chunk[4:])
                    else:
                        pcm_buffer.extend(chunk)
                    continue

                raw_text = msg.get("text")
                if not raw_text:
                    continue

                try:
                    data = json.loads(raw_text)
                except Exception:
                    await websocket.send_json({"type": "error", "message": "Invalid JSON frame"})
                    continue

                mtype = str(data.get("type", ""))
                if mtype == "init_session":
                    active_session_id = str(data.get("sessionId") or active_session_id)
                    tpl_id = str(data.get("templateId") or "ct_cap_default")
                    state = dictation_engine.get_or_create_state(active_session_id, template_id=tpl_id)
                    if isinstance(data.get("styleProfile"), dict):
                        try:
                            prof = StyleProfile.model_validate(data["styleProfile"])
                            state = dictation_engine.update_style_profile(active_session_id, prof)
                        except Exception:
                            pass
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "clear_audio_buffer":
                    pcm_buffer.clear()
                elif mtype == "commit_audio":
                    vad_ms = float(data.get("vadMs") or 0.0)
                    raw_pcm = bytes(pcm_buffer)
                    pcm_buffer.clear()
                    if not raw_pcm:
                        continue
                    state, notice = dictation_engine.process_pcm_audio(
                        session_id=active_session_id,
                        pcm_bytes=raw_pcm,
                        vad_ms=vad_ms,
                    )
                    if notice:
                        await websocket.send_json({"type": "error", "message": notice})
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "utterance_text":
                    state = dictation_engine.process_text_utterance(
                        session_id=active_session_id,
                        text=str(data.get("text") or ""),
                        source=str(data.get("source") or "text_input"),
                    )
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "undo_last":
                    state = dictation_engine.undo_last(active_session_id)
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "reset_session":
                    tpl_id = str(data.get("templateId") or "ct_cap_default")
                    state = dictation_engine.reset_session(active_session_id, tpl_id)
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "apply_remapped_template":
                    tpl_id = str(data.get("templateId") or "ct_cap_default")
                    ops = [DeltaOp.model_validate(o) for o in (data.get("ops") or []) if isinstance(o, dict)]
                    state = dictation_engine.apply_remapped_template(active_session_id, tpl_id, ops)
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "update_field_manual":
                    state = dictation_engine.manual_field_edit(
                        active_session_id, str(data.get("fieldId") or ""), str(data.get("text") or "")
                    )
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "resolve_flag":
                    state = dictation_engine.resolve_safety_flag(
                        active_session_id, str(data.get("flagId") or ""), str(data.get("action") or "confirm")
                    )
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "draft_impression":
                    state = dictation_engine.draft_impression(active_session_id)
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "apply_drafted_impression":
                    state = dictation_engine.apply_drafted_impression(active_session_id, str(data.get("text") or ""))
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "dismiss_drafted_impression":
                    state = dictation_engine.dismiss_drafted_impression(active_session_id)
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "insert_guideline":
                    state = dictation_engine.insert_guideline(active_session_id, str(data.get("guidelineId") or ""))
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "log_critical_comm":
                    state = dictation_engine.log_critical_comm(
                        active_session_id,
                        str(data.get("communicatedTo") or "Ordering Physician"),
                        str(data.get("method") or "Phone"),
                    )
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "apply_macro":
                    state = dictation_engine.apply_macro(active_session_id, str(data.get("macroId") or ""))
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "add_custom_macro":
                    macro = ClinicalVoiceMacro.model_validate(data.get("macro"))
                    state = dictation_engine.add_custom_macro(active_session_id, macro)
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "compare_prior_lesion":
                    state = dictation_engine.compare_prior_lesion(active_session_id, data.get("lesionId"))
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "update_patient_context":
                    patch = data.get("patch") if isinstance(data.get("patch"), dict) else {}
                    state = dictation_engine.update_patient_context(active_session_id, patch)
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "select_schedule_exam":
                    exam = ExamScheduleItem.model_validate(data.get("exam"))
                    state = dictation_engine.select_schedule_exam(active_session_id, exam)
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "update_style_profile":
                    prof = StyleProfile.model_validate(data.get("styleProfile"))
                    state = dictation_engine.update_style_profile(active_session_id, prof)
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "update_active_monitors":
                    mons = [str(x) for x in (data.get("activeMonitors") or ["monitor_1", "monitor_2"])]
                    state = dictation_engine.update_active_monitors(active_session_id, mons)
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "ingest_us_table":
                    state = dictation_engine.ingest_us_measurements(
                        session_id=active_session_id,
                        raw_text=str(data.get("rawText") or ""),
                        source=str(data.get("source") or "ge_logiq_e10_ocr"),
                        ocr_latency_ms=float(data.get("ocrLatencyMs") or 0.0),
                    )
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "resolve_us_discrepancy":
                    state = dictation_engine.resolve_us_discrepancy(
                        active_session_id, str(data.get("flagId") or "")
                    )
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "ingest_prior_headers":
                    headers = data.get("headers") if isinstance(data.get("headers"), list) else []
                    state = dictation_engine.ingest_prior_comparison_headers(
                        session_id=active_session_id,
                        headers=[h for h in headers if isinstance(h, dict)],
                        current_study_date=data.get("currentStudyDate"),
                        current_exam_name=data.get("currentExamName"),
                        primary_patient_hash=data.get("primaryPatientHash"),
                    )
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
                elif mtype == "toggle_prior_comparison":
                    state = dictation_engine.toggle_prior_comparison(
                        active_session_id,
                        str(data.get("comparisonId") or ""),
                        bool(data.get("included", True)),
                    )
                    await websocket.send_json(dictation_engine.serialize_sync_payload(state))
        except WebSocketDisconnect:
            return

    return app


app = create_app()
