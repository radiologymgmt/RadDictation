"""Canonical Pydantic v2 domain models for RadScribe Platform (v2.0.0).

Strictly Non-SaMD: models only represent human-created markings, metadata,
verified prior indices, deterministic math deltas, transcription QA flags,
and administrative configuration. No autonomous diagnostic fields are permitted.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .envelope import EventEnvelope, generate_uuidv7
from .enums import (
    AnatomyPlane,
    CriticalCommMethod,
    DeltaOpAction,
    EstimatedSide,
    ExtractionMethod,
    Laterality,
    LayoutMode,
    MarkingEventType,
    MeasurementUnit,
    MonitorSelectionMode,
    ParityIssueCode,
    PrimitiveType,
    PriorEventType,
    QAEventType,
    QAResolutionAction,
    QARuleType,
    QASeverity,
    QuadrantId,
    SafetyFlagCode,
    SafetySeverity,
    SessionStatus,
    StudyContext,
    UserRole,
)


class NormalizedPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x: float = Field(..., ge=0.0, le=1.0)
    y: float = Field(..., ge=0.0, le=1.0)


class NormalizedRect(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x: float = Field(..., ge=0.0, le=1.0)
    y: float = Field(..., ge=0.0, le=1.0)
    width: float = Field(..., gt=0.0, le=1.0)
    height: float = Field(..., gt=0.0, le=1.0)


class OrientationTags(BaseModel):
    """Viewport edge orientation tags (e.g., axial CT has R on viewer-left, L on viewer-right)."""

    model_config = ConfigDict(extra="forbid")

    left_edge: Optional[str] = Field(default=None, description="Anatomical tag on left edge (e.g. R, A, L).")
    right_edge: Optional[str] = Field(default=None, description="Anatomical tag on right edge (e.g. L, P, R).")
    top_edge: Optional[str] = Field(default=None, description="Anatomical tag on top edge (e.g. A, S, H).")
    bottom_edge: Optional[str] = Field(default=None, description="Anatomical tag on bottom edge (e.g. P, I, F).")


class HudMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    series_number: Optional[int] = Field(default=None, ge=0)
    image_number: Optional[int] = Field(default=None, ge=0)
    study_date: Optional[str] = Field(default=None, description="ISO date YYYY-MM-DD parsed from HUD.")
    study_context: StudyContext = Field(default=StudyContext.UNKNOWN)
    plane: AnatomyPlane = Field(default=AnatomyPlane.AXIAL)
    slice_location_mm: Optional[float] = Field(default=None)
    orientation_tags: OrientationTags = Field(default_factory=OrientationTags)


class MeasurementValue(BaseModel):
    """Canonical SI-normalized measurement payload (mm, mm2, HU) plus raw OCR/display fields."""

    model_config = ConfigDict(extra="forbid")

    raw_text: str = Field(..., min_length=1, description="Exact OCR or DICOM string (e.g. '18.4 x 12.1 mm').")
    display_value: Optional[float] = Field(default=None, description="Primary numeric value as displayed.")
    display_unit: Optional[MeasurementUnit] = Field(default=None)
    canonical_mm: Optional[float] = Field(default=None, ge=0.0, description="Primary linear value in mm.")
    long_axis_mm: Optional[float] = Field(default=None, ge=0.0, description="Bidirectional long axis in mm.")
    short_axis_mm: Optional[float] = Field(default=None, ge=0.0, description="Bidirectional short axis in mm.")
    mean_diameter_mm: Optional[float] = Field(default=None, ge=0.0, description="(long + short) / 2 in mm.")
    area_mm2: Optional[float] = Field(default=None, ge=0.0, description="ROI area normalized to mm2.")
    mean_hu: Optional[float] = Field(default=None, description="ROI mean Hounsfield Units.")
    min_hu: Optional[float] = Field(default=None, description="ROI min Hounsfield Units.")
    max_hu: Optional[float] = Field(default=None, description="ROI max Hounsfield Units.")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class MarkingEvent(EventEnvelope):
    """Captured radiologist marking event (marking.created | marking.updated | marking.deleted)."""

    event_type: MarkingEventType = Field(default=MarkingEventType.CREATED)
    marking_id: str = Field(default_factory=generate_uuidv7)
    monitor_id: Optional[str] = Field(default=None, description="Diagnostic monitor identifier (e.g. monitor_1, monitor_2).")
    display_label: Optional[str] = Field(default=None, description="Human-readable monitor label.")
    quadrant: QuadrantId = Field(default=QuadrantId.TOP_LEFT)
    primitive_type: PrimitiveType = Field(default=PrimitiveType.LINEAR_CALIPER)
    measurement: Optional[MeasurementValue] = Field(default=None)
    user_label: Optional[str] = Field(default=None, description="Human-typed callout or label text only.")
    hud: HudMetadata = Field(default_factory=HudMetadata)
    bbox_normalized: Optional[NormalizedRect] = Field(default=None, description="Tile-relative normalized bbox.")
    centroid_normalized: Optional[NormalizedPoint] = Field(default=None, description="Tile-relative centroid.")
    estimated_side: EstimatedSide = Field(
        default=EstimatedSide.UNKNOWN,
        description="Centroid-derived anatomical side relative to midline + orientation tags.",
    )
    ocr_latency_ms: Optional[float] = Field(default=None, ge=0.0)
    cited_in_report: bool = Field(default=False)
    linked_prior_id: Optional[str] = Field(default=None)


class PriorMarkingRecord(BaseModel):
    """Indexed marking from a prior exam. AI-extracted items require explicit human verification."""

    model_config = ConfigDict(extra="forbid")

    prior_marking_id: str = Field(default_factory=generate_uuidv7)
    event_type: PriorEventType = Field(default=PriorEventType.INDEXED)
    study_id: str = Field(..., min_length=1)
    study_date: str = Field(..., description="Prior exam ISO date YYYY-MM-DD.")
    modality: str = Field(default="CT_CAP")
    anatomy_section: Optional[str] = Field(default=None, description="Template section key (e.g. lungs_airways).")
    series_number: Optional[int] = Field(default=None, ge=0)
    image_number: Optional[int] = Field(default=None, ge=0)
    primitive_type: PrimitiveType = Field(default=PrimitiveType.LINEAR_CALIPER)
    measurement: MeasurementValue
    user_label: Optional[str] = Field(default=None)
    source_artifact_uri: Optional[str] = Field(default=None, description="De-identified GCS URI.")
    extraction_method: ExtractionMethod = Field(default=ExtractionMethod.DICOM_SR)
    verified: bool = Field(default=False, description="Must be True before linking in active clinical report.")
    verified_by: Optional[str] = Field(default=None)
    verified_at: Optional[datetime] = Field(default=None)

    @model_validator(mode="after")
    def validate_verification_fields(self) -> "PriorMarkingRecord":
        if self.verified and not self.verified_by:
            raise ValueError("verified_by is required when verified is True")
        return self


class GeminiPriorExtractionItem(BaseModel):
    """Strict Non-SaMD output item for flattened prior image extraction.

    extra='forbid' ensures any LLM attempt to output diagnostic impressions,
    pathology classifications, or unmarked findings fails validation.
    """

    model_config = ConfigDict(extra="forbid")

    series_number: Optional[int] = Field(default=None, ge=0)
    image_number: Optional[int] = Field(default=None, ge=0)
    study_date: Optional[str] = Field(default=None)
    primitive_type: PrimitiveType
    raw_measurement_text: str = Field(..., min_length=1)
    user_label: Optional[str] = Field(default=None)
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)


class GeminiPriorExtractionOutput(BaseModel):
    """Strict Non-SaMD container for Vertex AI Structured Outputs on flattened prior key images."""

    model_config = ConfigDict(extra="forbid")

    extracted_markings: list[GeminiPriorExtractionItem] = Field(default_factory=list)
    hud_series_number: Optional[int] = Field(default=None, ge=0)
    hud_image_number: Optional[int] = Field(default=None, ge=0)
    hud_study_date: Optional[str] = Field(default=None)


class LongitudinalDelta(BaseModel):
    """Deterministic arithmetic comparison between a CURRENT marking and a verified PRIOR marking."""

    model_config = ConfigDict(extra="forbid")

    current_marking_id: str
    prior_marking_id: str
    prior_study_date: str
    metric: Literal["linear_mm", "long_axis_mm", "short_axis_mm", "mean_diameter_mm", "area_mm2", "mean_hu"]
    current_value: float
    prior_value: float
    unit: str
    abs_delta: float
    pct_delta: Optional[float] = Field(default=None, description="None when prior_value == 0.")
    is_previously_unmeasured: bool = Field(default=False)
    secondary_short_axis_abs_delta: Optional[float] = Field(default=None)
    secondary_short_axis_pct_delta: Optional[float] = Field(default=None)
    formatted_citation: str


class RuntimeFlags(BaseModel):
    """Global fail-closed AI kill-switch stored at Firestore system_config/runtime_flags."""

    model_config = ConfigDict(extra="forbid")

    ai_enabled: bool = Field(default=False)
    ai_enabled_until: Optional[datetime] = Field(
        default=None,
        description="Explicit UTC expiration timestamp. Backend fails closed when now >= ai_enabled_until.",
    )
    auto_shutoff_minutes: int = Field(default=60, ge=5, le=480)
    cds_assist_enabled: bool = Field(
        default=False,
        description="Opt-in toggle for human-reviewed CDS-assist helpers (AI Impression draft, ACR/Fleischner cards, critical triage).",
    )
    active_modality: str = Field(default="CT_CAP")
    updated_by: str = Field(default="system_seed")
    updated_at: Optional[datetime] = Field(default=None)


class QAConfig(BaseModel):
    """Deterministic Non-SaMD transcription QA thresholds."""

    model_config = ConfigDict(extra="forbid")

    numeric_tolerance_mm: float = Field(default=0.5, ge=0.0, le=10.0)
    enforce_series_image_citation: bool = Field(default=True)
    enable_laterality_soft_check: bool = Field(default=True)
    enable_unreferenced_caliper_check: bool = Field(default=True)
    voice_window_lookback_sec: int = Field(default=15, ge=1, le=120)
    voice_window_lookahead_sec: int = Field(default=5, ge=0, le=30)


class QAFlagEvent(EventEnvelope):
    """Non-SaMD transcription verification flag (qa.flag_raised | qa.flag_resolved)."""

    event_type: QAEventType = Field(default=QAEventType.RAISED)
    flag_id: str = Field(default_factory=generate_uuidv7)
    rule_type: QARuleType
    severity: QASeverity = Field(default=QASeverity.WARNING)
    marking_id: Optional[str] = Field(default=None)
    message: str
    dictated_text: Optional[str] = Field(default=None)
    dictated_value_mm: Optional[float] = Field(default=None)
    caliper_value_mm: Optional[float] = Field(default=None)
    caliper_display: Optional[str] = Field(default=None)
    resolution: QAResolutionAction = Field(default=QAResolutionAction.PENDING)
    resolved_by: Optional[str] = Field(default=None)
    resolved_at: Optional[datetime] = Field(default=None)


class HudRegexRules(BaseModel):
    model_config = ConfigDict(extra="forbid")

    series: str = Field(default=r"(?:Se|Ser|Series)\s*[:#]?\s*(\d+)")
    image: str = Field(default=r"(?:Im|Img|Image)\s*[:#]?\s*(\d+)")
    study_date: str = Field(default=r"(\d{4}[-/]\d{2}[-/]\d{2}|\d{2}[-/]\d{2}[-/]\d{4})")
    slice_location: Optional[str] = Field(default=r"(?:Loc|Pos|Z)\s*[:=]?\s*(-?\d+(?:\.\d+)?)")
    measurement: str = Field(
        default=r"(\d+(?:\.\d+)?)\s*(?:[x×]\s*(\d+(?:\.\d+)?)\s*)?(mm2|cm2|mm|cm|HU|deg|cm/s)\b"
    )
    orientation: str = Field(default=r"\b([RLAPSIHF])\b")


class ModalityConfig(BaseModel):
    """Pluggable modality registry definition (CT_CAP default + CT_NEURO, CTA, MRI, US, XRAY)."""

    model_config = ConfigDict(extra="forbid")

    modality_id: str = Field(..., min_length=2)
    display_name: str
    description: str = Field(default="")
    supported_layouts: list[LayoutMode] = Field(
        default_factory=lambda: [LayoutMode.GRID_2X2, LayoutMode.SPLIT_1X2, LayoutMode.SINGLE_1X1]
    )
    hud_regex: HudRegexRules = Field(default_factory=HudRegexRules)
    section_routing_keywords: dict[str, list[str]] = Field(default_factory=dict)
    default_template_id: str = Field(default="ct_cap_default")
    enabled: bool = Field(default=True)


class ViewportCalibration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quadrant_id: QuadrantId
    viewport_rect: NormalizedRect
    hud_series_image_rect: NormalizedRect
    hud_study_date_rect: NormalizedRect
    hud_orientation_left_rect: Optional[NormalizedRect] = None
    hud_orientation_right_rect: Optional[NormalizedRect] = None
    phi_redaction_rects: list[NormalizedRect] = Field(default_factory=list)


class MonitorInfo(BaseModel):
    """Physical diagnostic monitor metadata reported by the workstation agent."""

    model_config = ConfigDict(extra="forbid")

    monitor_id: str = Field(..., min_length=1, description="Logical ID (e.g. monitor_1, monitor_2).")
    os_index: int = Field(default=1, ge=0)
    label: str = Field(default="Display 1")
    left: int = 0
    top: int = 0
    width: int = Field(default=1920, ge=320)
    height: int = Field(default=1080, ge=240)
    dpi_scale: float = Field(default=1.0, ge=0.5, le=4.0)
    is_primary: bool = False


class MonitorCalibration(BaseModel):
    """Independent per-monitor normalized (0.0-1.0) layout and PHI masks for dual-monitor setups."""

    model_config = ConfigDict(extra="forbid")

    monitor_id: str = Field(..., min_length=1)
    label: str = Field(default="Monitor 1")
    layout_mode: LayoutMode = Field(default=LayoutMode.GRID_2X2)
    study_context_hint: StudyContext = Field(default=StudyContext.CURRENT)
    dpi_scale: float = Field(default=1.0, ge=0.5, le=4.0)
    global_phi_redaction_rects: list[NormalizedRect] = Field(default_factory=list)
    viewports: list[ViewportCalibration] = Field(..., min_length=1)


class CalibrationProfile(BaseModel):
    """Window-relative normalized (0.0-1.0) PACS calibration profile, DPI-aware, single or dual monitor."""

    model_config = ConfigDict(extra="forbid")

    profile_id: str = Field(..., min_length=2)
    vendor_name: str
    layout_mode: LayoutMode = Field(default=LayoutMode.GRID_2X2)
    reference_width_px: int = Field(default=1920, ge=320)
    reference_height_px: int = Field(default=1080, ge=240)
    dpi_scale: float = Field(default=1.0, ge=0.5, le=4.0)
    window_title_regex: str = Field(default=r"RadScribe Mock PACS|Sectra|Visage|Horos")
    monitor_selection_mode: MonitorSelectionMode = Field(default=MonitorSelectionMode.BOTH)
    global_phi_redaction_rects: list[NormalizedRect] = Field(default_factory=list)
    viewports: list[ViewportCalibration] = Field(..., min_length=1)
    monitors: list[MonitorCalibration] = Field(default_factory=list)


class RadiologistPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferred_length_unit: Literal["mm", "cm"] = Field(default="mm")
    decimal_places: int = Field(default=1, ge=0, le=2)
    citation_format: Literal["long", "short"] = Field(
        default="long", description="long: (Series 4, Image 112) | short: (Se 4, Im 112)"
    )
    custom_macros: dict[str, str] = Field(default_factory=dict)


class UserProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str
    email: str
    display_name: str
    roles: list[UserRole] = Field(default_factory=lambda: [UserRole.RADIOLOGIST])
    active: bool = Field(default=True)
    preferences: RadiologistPreferences = Field(default_factory=RadiologistPreferences)
    created_at: Optional[datetime] = None


class PairingToken(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(..., min_length=6, max_length=16)
    user_id: str
    workstation_label: str = Field(default="Reading Room Workstation")
    expires_at: datetime
    used: bool = Field(default=False)
    revoked: bool = Field(default=False)
    workstation_id: Optional[str] = None


class ReportSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section_key: str
    title: str
    default_normal_text: str
    placeholder_tag: str
    order: int = Field(ge=0)


class VoiceMacro(BaseModel):
    model_config = ConfigDict(extra="forbid")

    macro_id: str
    trigger_phrase: str
    hotkey: Optional[str] = None
    action: Literal["fill_normal_unannotated", "insert_section_text", "insert_last_caliper"]
    target_section_key: Optional[str] = None
    text_body: Optional[str] = None


class ReportTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template_id: str
    name: str
    modality_id: str = Field(default="CT_CAP")
    version: str = Field(default="1.0.0")
    sections: list[ReportSection] = Field(..., min_length=1)
    macros: list[VoiceMacro] = Field(default_factory=list)


class MeasurementTokenNode(BaseModel):
    """Structured TipTap atomic inline node payload stored in ReportDocument."""

    model_config = ConfigDict(extra="forbid")

    token_id: str = Field(default_factory=generate_uuidv7)
    marking_id: str
    prior_marking_id: Optional[str] = None
    raw_ocr: str
    canonical_mm: Optional[float] = None
    display_text: str
    series_number: Optional[int] = None
    image_number: Optional[int] = None
    monitor_id: Optional[str] = None
    quadrant: QuadrantId = QuadrantId.TOP_LEFT
    citation_text: str
    delta_summary: Optional[str] = None
    qa_status: Literal["clean", "warning", "soft_notice", "resolved"] = "clean"


class ReportDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_id: str = Field(default_factory=generate_uuidv7)
    session_id: str
    template_id: str
    modality_id: str = Field(default="CT_CAP")
    author_user_id: str
    section_contents: dict[str, str] = Field(default_factory=dict)
    tokens: list[MeasurementTokenNode] = Field(default_factory=list)
    signed_off: bool = Field(default=False)
    signed_off_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class Session(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(default_factory=generate_uuidv7)
    radiologist_user_id: str
    workstation_id: Optional[str] = None
    modality_id: str = Field(default="CT_CAP")
    template_id: str = Field(default="ct_cap_default")
    demo_case_id: Optional[str] = None
    prior_study_id: Optional[str] = None
    status: SessionStatus = Field(default=SessionStatus.ACTIVE)
    unlinked_marking_queue: list[str] = Field(default_factory=list)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class DictationTranscriptEvent(EventEnvelope):
    event_type: Literal["dictation.interim", "dictation.final"] = "dictation.final"
    transcript_id: str = Field(default_factory=generate_uuidv7)
    text: str
    is_final: bool = True
    audio_duration_sec: float = Field(default=0.0, ge=0.0)
    provider: Literal["cloud_stt_v2", "mock_stt", "keyboard_fallback"] = "keyboard_fallback"
    bound_marking_ids: list[str] = Field(default_factory=list)
    requires_disambiguation: bool = Field(default=False)
    candidate_marking_ids: list[str] = Field(default_factory=list)


class UsageTelemetryEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    usage_id: str = Field(default_factory=generate_uuidv7)
    session_id: Optional[str] = None
    provider: Literal["vertex_gemini", "cloud_stt_v2"]
    model_name: str
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    audio_seconds: float = Field(default=0.0, ge=0.0)
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    recorded_at: Optional[datetime] = None


class AuditLogEntry(BaseModel):
    """Immutable append-only provenance record (Firestore rules deny update/delete)."""

    model_config = ConfigDict(extra="forbid")

    entry_id: str = Field(default_factory=generate_uuidv7)
    timestamp: datetime
    actor_user_id: str
    actor_roles: list[UserRole] = Field(default_factory=list)
    action: str = Field(
        ...,
        description="e.g. marking.captured, ai.flag_toggled, prior.verified, qa.resolved, report.signed_off",
    )
    session_id: Optional[str] = None
    workstation_id: Optional[str] = None
    ai_enabled_at_event: bool = Field(default=False)
    details: dict[str, Any] = Field(default_factory=dict)


class DemoCasePreset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    title: str
    description: str
    modality_id: str = Field(default="CT_CAP")
    template_id: str = Field(default="ct_cap_default")
    current_study_date: str
    prior_study_id: str
    prior_study_date: str
    prior_report_summary: str
    prior_markings: list[PriorMarkingRecord] = Field(default_factory=list)
    scripted_demo_steps: list[str] = Field(default_factory=list)


class SuggestionRecord(BaseModel):
    """User-submitted workflow/product improvement suggestion from the Help section."""

    model_config = ConfigDict(extra="forbid")

    suggestion_id: str = Field(default_factory=generate_uuidv7)
    category: Literal["workflow", "templates", "priors_upload", "calibration", "qa_rules", "other"] = "workflow"
    title: str = Field(..., min_length=3, max_length=160)
    description: str = Field(..., min_length=5, max_length=4000)
    submitted_by: str
    page_context: Optional[str] = Field(default=None, max_length=120)
    status: Literal["submitted", "reviewed", "planned"] = "submitted"
    created_at: Optional[datetime] = None


class DeltaMeasurement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: float
    unit: Literal["mm", "cm", "HU", "%"]
    dimension_label: Optional[str] = None


class DeltaOp(BaseModel):
    """Compact structured patch routed from free-speech dictation to a template field."""

    model_config = ConfigDict(extra="forbid")

    op_id: str = Field(default_factory=generate_uuidv7)
    action: DeltaOpAction = Field(default=DeltaOpAction.UPSERT)
    field_id: str = Field(..., min_length=1)
    value: str = Field(default="")
    laterality: Laterality = Field(default=Laterality.UNSPECIFIED)
    measurements: list[DeltaMeasurement] = Field(default_factory=list)
    is_negated: bool = False
    target_op_id: Optional[str] = None
    acr_critical_cue: Optional[str] = None


class FieldState(BaseModel):
    """Structured state for a single template section with utterance provenance."""

    model_config = ConfigDict(extra="forbid")

    field_id: str
    text: str
    is_abnormal: bool = False
    is_modified: bool = False
    laterality: Laterality = Field(default=Laterality.UNSPECIFIED)
    measurements: list[DeltaMeasurement] = Field(default_factory=list)
    source_utterance_ids: list[str] = Field(default_factory=list)
    provenance_badge: Optional[str] = None


class TranscriptUtterance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    utterance_id: str = Field(default_factory=generate_uuidv7)
    text: str
    timestamp_ms: int
    source: Literal[
        "mic_pcm",
        "text_input",
        "sample_case",
        "voice_macro",
        "prior_compare",
        "guideline_insert",
        "pacs_us_table",
        "pacs_prior_hud",
    ] = "text_input"
    is_fast_command: bool = False
    command_action: Optional[str] = None
    total_ms: float = Field(default=0.0, ge=0.0)


class TrackedPriorLesion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lesion_id: str
    label: str
    field_id: str
    size_mm: float = Field(default=0.0, ge=0.0)
    laterality: Laterality = Field(default=Laterality.UNSPECIFIED)
    prior_marking_id: Optional[str] = None


class PriorStudySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    study_date: str
    modality: str
    summary: str
    tracked_lesions: list[TrackedPriorLesion] = Field(default_factory=list)


class PatientContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accession_number: str = "RAD-2026-10482"
    patient_sex: Literal["M", "F", "U"] = "F"
    patient_age: int = Field(default=58, ge=0, le=120)
    comparison_enabled: bool = True
    indication_override: Optional[str] = None
    prior_study: Optional[PriorStudySummary] = None


class ExamScheduleItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schedule_id: str
    scheduled_time: str
    accession_number: str
    patient_label: str
    patient_sex: Literal["M", "F", "U"] = "U"
    patient_age: int = Field(default=50, ge=0, le=120)
    modality: str
    exam_name: str
    template_id: str
    indication: str
    prior_date: Optional[str] = None
    prior_summary: Optional[str] = None


class ClinicalVoiceMacro(BaseModel):
    model_config = ConfigDict(extra="forbid")

    macro_id: str = Field(default_factory=generate_uuidv7)
    trigger_phrase: str = Field(..., min_length=1)
    label: str = Field(..., min_length=1)
    field_id: str = Field(..., min_length=1)
    text: str = Field(..., min_length=1)
    laterality: Laterality = Field(default=Laterality.UNSPECIFIED)
    is_abnormal: bool = True
    modalities: list[str] = Field(default_factory=lambda: ["CT_CAP", "CT", "MRI", "XR"])


class FewShotStyleExample(BaseModel):
    model_config = ConfigDict(extra="forbid")

    narrative: str
    field_id: str
    formatted_value: str


class StyleProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: str = Field(default_factory=generate_uuidv7)
    radiologist_name: str = "Attending Radiologist"
    modality: Literal["ALL", "XR", "CT", "MRI", "CT_CAP", "US"] = "ALL"
    unit_rule: Literal["mm_under_10_cm_over", "always_mm", "always_cm"] = "mm_under_10_cm_over"
    us_decimal_places: int = Field(default=1, ge=0, le=2)
    us_volume_unit: Literal["mL", "cc"] = "mL"
    comparison_date_format: Literal["MM/DD/YYYY", "YYYY-MM-DD", "Month DD, YYYY"] = "MM/DD/YYYY"
    impression_format: Literal["numbered", "bulleted", "prose"] = "numbered"
    section_header_case: Literal["UPPER", "Title"] = "UPPER"
    phrasing_rules: list[str] = Field(default_factory=list)
    hardcoded_replacements: dict[str, str] = Field(default_factory=dict)
    few_shot_examples: list[FewShotStyleExample] = Field(default_factory=list)
    updated_at: Optional[datetime] = None


class SafetyFlag(BaseModel):
    model_config = ConfigDict(extra="forbid")

    flag_id: str = Field(default_factory=generate_uuidv7)
    code: SafetyFlagCode
    severity: SafetySeverity = Field(default=SafetySeverity.WARNING)
    field_id: str
    message: str
    spoken_laterality: Optional[Laterality] = None
    target_laterality: Optional[Laterality] = None
    decision_probability: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    resolved: bool = False
    resolution_action: Optional[Literal["confirm", "swap_side", "dismiss", "comm_logged"]] = None


class GuidelineRecommendation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    guideline_id: str
    guideline_name: str
    citation_source: str
    trigger_field_id: str
    trigger_finding: str
    recommendation_text: str
    applied: bool = False


class ParityIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    issue_id: str
    code: ParityIssueCode
    severity: SafetySeverity = Field(default=SafetySeverity.WARNING)
    field_id: Optional[str] = None
    message: str


class CriticalCommunicationLog(BaseModel):
    model_config = ConfigDict(extra="forbid")

    log_id: str = Field(default_factory=generate_uuidv7)
    communicated_to: str = Field(..., min_length=1)
    method: CriticalCommMethod = Field(default=CriticalCommMethod.PHONE)
    timestamp_iso: str
    finding_summary: str


class LatencyMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vad_ms: float = 0.0
    stage1_asr_ms: float = 0.0
    stage2_router_ms: float = 0.0
    decisions_ms: float = 0.0
    safety_render_ms: float = 0.0
    total_e2e_ms: float = 0.0
    prompt_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    model_used: str = "deterministic"


class USMeasurementRow(BaseModel):
    """Single canonical ultrasound measurement extracted from GE LOGIQ E10 table, worksheet, or DICOM SR."""

    model_config = ConfigDict(extra="forbid")

    raw_label: str
    canonical_key: str
    value: float
    unit: Literal["cm", "mm", "mL", "cc", "cm/s", "bpm", "ratio"] = "cm"
    method: Optional[str] = None
    page_number: int = Field(default=1, ge=1)
    source: Literal["ge_logiq_e10_ocr", "tech_worksheet", "dicom_sr"] = "ge_logiq_e10_ocr"


class USDiscrepancyFlag(BaseModel):
    """Non-blocking mathematical or scanner-vs-worksheet discrepancy alert (Strictly Non-SaMD)."""

    model_config = ConfigDict(extra="forbid")

    flag_id: str = Field(default_factory=generate_uuidv7)
    organ_key: str
    field_id: str
    kind: Literal["ellipsoid_math", "worksheet_mismatch", "plausibility"]
    message: str
    scanner_value: Optional[str] = None
    comparison_value: Optional[str] = None
    resolved: bool = False


class USMeasurementBatchEvent(BaseModel):
    """Batch of de-identified GE LOGIQ E10 ultrasound measurements from a PACS viewport or worksheet."""

    model_config = ConfigDict(extra="forbid")

    batch_id: str = Field(default_factory=generate_uuidv7)
    vendor: Literal["GE_LOGIQ_E10"] = "GE_LOGIQ_E10"
    source: Literal["ge_logiq_e10_ocr", "tech_worksheet", "dicom_sr"] = "ge_logiq_e10_ocr"
    page_number: int = Field(default=1, ge=1)
    total_pages: int = Field(default=1, ge=1)
    series_label: Optional[str] = None
    image_label: Optional[str] = None
    rows: list[USMeasurementRow] = Field(default_factory=list)
    ocr_latency_ms: float = Field(default=0.0, ge=0.0)


class PriorComparisonEntry(BaseModel):
    """Prior or companion study extracted verbatim from PACS viewport headers (Exam Name + Date of Service)."""

    model_config = ConfigDict(extra="forbid")

    comparison_id: str = Field(default_factory=generate_uuidv7)
    exam_name: str = Field(..., min_length=1)
    date_of_service: str = Field(..., min_length=4)
    modality: Optional[str] = None
    monitor_id: Optional[str] = None
    source: Literal["pacs_hud", "worklist", "manual"] = "pacs_hud"
    included: bool = True


class FieldDiffItem(BaseModel):
    """De-identified draft-to-final edit captured on report sign-off/copy."""

    model_config = ConfigDict(extra="forbid")

    field_id: str
    initial_text: str
    final_text: str
    edit_type: Literal["phrasing", "rounding", "unit", "structure", "addition"] = "phrasing"


class ReportDiffRecord(BaseModel):
    """Append-only de-identified report sign-off diff for Weekly/Monthly/Quarterly rule review."""

    model_config = ConfigDict(extra="forbid")

    diff_id: str = Field(default_factory=generate_uuidv7)
    session_id: str
    radiologist_id: str
    template_id: str
    modality: str
    signed_at: Optional[datetime] = None
    field_diffs: list[FieldDiffItem] = Field(default_factory=list)


class RuleProposal(BaseModel):
    """Clinician/Admin-reviewable phrasing, rounding, or template update proposal from cadence review."""

    model_config = ConfigDict(extra="forbid")

    proposal_id: str = Field(default_factory=generate_uuidv7)
    cadence: Literal["weekly", "monthly", "quarterly"] = "weekly"
    scope: Literal["user", "practice"] = "user"
    radiologist_id: Optional[str] = None
    template_id: Optional[str] = None
    modality: str = "ALL"
    field_id: Optional[str] = None
    rule_kind: Literal["phrasing_replace", "rounding_unit", "sub_template", "template_baseline", "hygiene_archive"] = (
        "phrasing_replace"
    )
    title: str
    before_example: str
    after_example: str
    occurrence_count: int = Field(default=1, ge=1)
    consistency_pct: float = Field(default=100.0, ge=0.0, le=100.0)
    contributing_users: list[str] = Field(default_factory=list)
    status: Literal["pending_review", "approved", "dismissed", "rolled_back"] = "pending_review"
    created_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    resolved_by: Optional[str] = None


class SessionDictationState(BaseModel):
    """Persistent Firestore-backed structured dictation state for a reading session."""

    model_config = ConfigDict(extra="forbid")

    session_id: str
    template_id: str = "mri_abdomen_pelvis"
    patient_context: PatientContext = Field(default_factory=PatientContext)
    style_profile: StyleProfile = Field(default_factory=StyleProfile)
    fields: dict[str, FieldState] = Field(default_factory=dict)
    utterances: list[TranscriptUtterance] = Field(default_factory=list)
    safety_flags: list[SafetyFlag] = Field(default_factory=list)
    guidelines: list[GuidelineRecommendation] = Field(default_factory=list)
    parity_issues: list[ParityIssue] = Field(default_factory=list)
    critical_comms: list[CriticalCommunicationLog] = Field(default_factory=list)
    us_measurements: list[USMeasurementRow] = Field(default_factory=list)
    us_pages_captured: list[int] = Field(default_factory=list)
    us_total_pages: int = 0
    us_discrepancies: list[USDiscrepancyFlag] = Field(default_factory=list)
    prior_comparisons: list[PriorComparisonEntry] = Field(default_factory=list)
    cross_patient_warning: Optional[str] = None
    drafted_impression: Optional[str] = None
    undo_depth: int = 0
    last_metrics: Optional[LatencyMetrics] = None
    active_monitors: list[str] = Field(default_factory=lambda: ["monitor_1", "monitor_2"])
    updated_at: Optional[datetime] = None
