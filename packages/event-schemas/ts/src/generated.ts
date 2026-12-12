// AUTO-GENERATED from packages/event-schemas/python/radscribe_schemas/models.py
// Do NOT edit manually. Re-run: python packages/event-schemas/scripts/generate_schemas.py

import { z } from "zod";

export const SCHEMA_VERSION = "2.0.0" as const;

export const EventEnvelopeSchema = z.object({
  "event_id": z.string().optional(),
  "schema_version": z.string().optional(),
  "event_type": z.string().min(3),
  "session_id": z.string().min(1),
  "workstation_id": z.string().min(1),
  "sequence_num": z.number().int().min(0),
  "client_ts_ms": z.number().int().min(0).optional(),
  "server_ts_ms": z.number().int().min(0).nullable().optional(),
}).strict();
export type EventEnvelope = z.infer<typeof EventEnvelopeSchema>;

export const MarkingEventSchema = z.object({
  "event_id": z.string().optional(),
  "schema_version": z.string().optional(),
  "event_type": z.enum(["marking.created", "marking.updated", "marking.deleted"]).optional(),
  "session_id": z.string().min(1),
  "workstation_id": z.string().min(1),
  "sequence_num": z.number().int().min(0),
  "client_ts_ms": z.number().int().min(0).optional(),
  "server_ts_ms": z.number().int().min(0).nullable().optional(),
  "marking_id": z.string().optional(),
  "quadrant": z.enum(["top_left", "top_right", "bottom_left", "bottom_right", "primary"]).optional(),
  "primitive_type": z.enum(["linear_caliper", "bidirectional_caliper", "roi_polygon_or_ellipse", "arrow_pointer", "text_callout"]).optional(),
  "measurement": z.object({
  "raw_text": z.string().min(1),
  "display_value": z.number().nullable().optional(),
  "display_unit": z.enum(["mm", "cm", "mm2", "cm2", "HU", "deg", "cm/s", "ratio"]).nullable().optional(),
  "canonical_mm": z.number().min(0.0).nullable().optional(),
  "long_axis_mm": z.number().min(0.0).nullable().optional(),
  "short_axis_mm": z.number().min(0.0).nullable().optional(),
  "mean_diameter_mm": z.number().min(0.0).nullable().optional(),
  "area_mm2": z.number().min(0.0).nullable().optional(),
  "mean_hu": z.number().nullable().optional(),
  "min_hu": z.number().nullable().optional(),
  "max_hu": z.number().nullable().optional(),
  "confidence": z.number().min(0.0).max(1.0).optional(),
}).strict().nullable().optional(),
  "user_label": z.string().nullable().optional(),
  "hud": z.object({
  "series_number": z.number().int().min(0).nullable().optional(),
  "image_number": z.number().int().min(0).nullable().optional(),
  "study_date": z.string().nullable().optional(),
  "study_context": z.enum(["CURRENT", "PRIOR", "UNKNOWN"]).optional(),
  "plane": z.enum(["axial", "coronal", "sagittal", "oblique", "unknown"]).optional(),
  "slice_location_mm": z.number().nullable().optional(),
  "orientation_tags": z.object({
  "left_edge": z.string().nullable().optional(),
  "right_edge": z.string().nullable().optional(),
  "top_edge": z.string().nullable().optional(),
  "bottom_edge": z.string().nullable().optional(),
}).strict().optional(),
}).strict().optional(),
  "bbox_normalized": z.object({
  "x": z.number().min(0.0).max(1.0),
  "y": z.number().min(0.0).max(1.0),
  "width": z.number().gt(0.0).max(1.0),
  "height": z.number().gt(0.0).max(1.0),
}).strict().nullable().optional(),
  "centroid_normalized": z.object({
  "x": z.number().min(0.0).max(1.0),
  "y": z.number().min(0.0).max(1.0),
}).strict().nullable().optional(),
  "estimated_side": z.enum(["left", "right", "midline", "unknown"]).optional(),
  "ocr_latency_ms": z.number().min(0.0).nullable().optional(),
  "cited_in_report": z.boolean().optional(),
  "linked_prior_id": z.string().nullable().optional(),
}).strict();
export type MarkingEvent = z.infer<typeof MarkingEventSchema>;

export const PriorMarkingRecordSchema = z.object({
  "prior_marking_id": z.string().optional(),
  "event_type": z.enum(["prior.finding_indexed", "prior.finding_verified"]).optional(),
  "study_id": z.string().min(1),
  "study_date": z.string(),
  "modality": z.string().optional(),
  "anatomy_section": z.string().nullable().optional(),
  "series_number": z.number().int().min(0).nullable().optional(),
  "image_number": z.number().int().min(0).nullable().optional(),
  "primitive_type": z.enum(["linear_caliper", "bidirectional_caliper", "roi_polygon_or_ellipse", "arrow_pointer", "text_callout"]).optional(),
  "measurement": z.object({
  "raw_text": z.string().min(1),
  "display_value": z.number().nullable().optional(),
  "display_unit": z.enum(["mm", "cm", "mm2", "cm2", "HU", "deg", "cm/s", "ratio"]).nullable().optional(),
  "canonical_mm": z.number().min(0.0).nullable().optional(),
  "long_axis_mm": z.number().min(0.0).nullable().optional(),
  "short_axis_mm": z.number().min(0.0).nullable().optional(),
  "mean_diameter_mm": z.number().min(0.0).nullable().optional(),
  "area_mm2": z.number().min(0.0).nullable().optional(),
  "mean_hu": z.number().nullable().optional(),
  "min_hu": z.number().nullable().optional(),
  "max_hu": z.number().nullable().optional(),
  "confidence": z.number().min(0.0).max(1.0).optional(),
}).strict(),
  "user_label": z.string().nullable().optional(),
  "source_artifact_uri": z.string().nullable().optional(),
  "extraction_method": z.enum(["dicom_sr", "dicom_gsps", "gemini_ocr", "manual_entry"]).optional(),
  "verified": z.boolean().optional(),
  "verified_by": z.string().nullable().optional(),
  "verified_at": z.string().nullable().optional(),
}).strict();
export type PriorMarkingRecord = z.infer<typeof PriorMarkingRecordSchema>;

export const GeminiPriorExtractionOutputSchema = z.object({
  "extracted_markings": z.array(z.object({
  "series_number": z.number().int().min(0).nullable().optional(),
  "image_number": z.number().int().min(0).nullable().optional(),
  "study_date": z.string().nullable().optional(),
  "primitive_type": z.enum(["linear_caliper", "bidirectional_caliper", "roi_polygon_or_ellipse", "arrow_pointer", "text_callout"]),
  "raw_measurement_text": z.string().min(1),
  "user_label": z.string().nullable().optional(),
  "confidence": z.number().min(0.0).max(1.0).optional(),
}).strict()).optional(),
  "hud_series_number": z.number().int().min(0).nullable().optional(),
  "hud_image_number": z.number().int().min(0).nullable().optional(),
  "hud_study_date": z.string().nullable().optional(),
}).strict();
export type GeminiPriorExtractionOutput = z.infer<typeof GeminiPriorExtractionOutputSchema>;

export const LongitudinalDeltaSchema = z.object({
  "current_marking_id": z.string(),
  "prior_marking_id": z.string(),
  "prior_study_date": z.string(),
  "metric": z.enum(["linear_mm", "long_axis_mm", "short_axis_mm", "mean_diameter_mm", "area_mm2", "mean_hu"]),
  "current_value": z.number(),
  "prior_value": z.number(),
  "unit": z.string(),
  "abs_delta": z.number(),
  "pct_delta": z.number().nullable().optional(),
  "is_previously_unmeasured": z.boolean().optional(),
  "secondary_short_axis_abs_delta": z.number().nullable().optional(),
  "secondary_short_axis_pct_delta": z.number().nullable().optional(),
  "formatted_citation": z.string(),
}).strict();
export type LongitudinalDelta = z.infer<typeof LongitudinalDeltaSchema>;

export const RuntimeFlagsSchema = z.object({
  "ai_enabled": z.boolean().optional(),
  "ai_enabled_until": z.string().nullable().optional(),
  "auto_shutoff_minutes": z.number().int().min(5).max(480).optional(),
  "active_modality": z.string().optional(),
  "updated_by": z.string().optional(),
  "updated_at": z.string().nullable().optional(),
}).strict();
export type RuntimeFlags = z.infer<typeof RuntimeFlagsSchema>;

export const QAConfigSchema = z.object({
  "numeric_tolerance_mm": z.number().min(0.0).max(10.0).optional(),
  "enforce_series_image_citation": z.boolean().optional(),
  "enable_laterality_soft_check": z.boolean().optional(),
  "enable_unreferenced_caliper_check": z.boolean().optional(),
  "voice_window_lookback_sec": z.number().int().min(1).max(120).optional(),
  "voice_window_lookahead_sec": z.number().int().min(0).max(30).optional(),
}).strict();
export type QAConfig = z.infer<typeof QAConfigSchema>;

export const QAFlagEventSchema = z.object({
  "event_id": z.string().optional(),
  "schema_version": z.string().optional(),
  "event_type": z.enum(["qa.flag_raised", "qa.flag_resolved"]).optional(),
  "session_id": z.string().min(1),
  "workstation_id": z.string().min(1),
  "sequence_num": z.number().int().min(0),
  "client_ts_ms": z.number().int().min(0).optional(),
  "server_ts_ms": z.number().int().min(0).nullable().optional(),
  "flag_id": z.string().optional(),
  "rule_type": z.enum(["numeric_mismatch", "unit_mismatch", "laterality_soft_check", "unreferenced_caliper", "missing_citation"]),
  "severity": z.enum(["warning", "soft_notice"]).optional(),
  "marking_id": z.string().nullable().optional(),
  "message": z.string(),
  "dictated_text": z.string().nullable().optional(),
  "dictated_value_mm": z.number().nullable().optional(),
  "caliper_value_mm": z.number().nullable().optional(),
  "caliper_display": z.string().nullable().optional(),
  "resolution": z.enum(["pending", "accept_caliper", "keep_dictated", "dismissed"]).optional(),
  "resolved_by": z.string().nullable().optional(),
  "resolved_at": z.string().nullable().optional(),
}).strict();
export type QAFlagEvent = z.infer<typeof QAFlagEventSchema>;

export const ModalityConfigSchema = z.object({
  "modality_id": z.string().min(2),
  "display_name": z.string(),
  "description": z.string().optional(),
  "supported_layouts": z.array(z.enum(["2x2", "1x2", "1x1"])).optional(),
  "hud_regex": z.object({
  "series": z.string().optional(),
  "image": z.string().optional(),
  "study_date": z.string().optional(),
  "slice_location": z.string().nullable().optional(),
  "measurement": z.string().optional(),
  "orientation": z.string().optional(),
}).strict().optional(),
  "section_routing_keywords": z.record(z.string(), z.array(z.string())).optional(),
  "default_template_id": z.string().optional(),
  "enabled": z.boolean().optional(),
}).strict();
export type ModalityConfig = z.infer<typeof ModalityConfigSchema>;

export const CalibrationProfileSchema = z.object({
  "profile_id": z.string().min(2),
  "vendor_name": z.string(),
  "layout_mode": z.enum(["2x2", "1x2", "1x1"]).optional(),
  "reference_width_px": z.number().int().min(320).optional(),
  "reference_height_px": z.number().int().min(240).optional(),
  "dpi_scale": z.number().min(0.5).max(4.0).optional(),
  "window_title_regex": z.string().optional(),
  "global_phi_redaction_rects": z.array(z.object({
  "x": z.number().min(0.0).max(1.0),
  "y": z.number().min(0.0).max(1.0),
  "width": z.number().gt(0.0).max(1.0),
  "height": z.number().gt(0.0).max(1.0),
}).strict()).optional(),
  "viewports": z.array(z.object({
  "quadrant_id": z.enum(["top_left", "top_right", "bottom_left", "bottom_right", "primary"]),
  "viewport_rect": z.object({
  "x": z.number().min(0.0).max(1.0),
  "y": z.number().min(0.0).max(1.0),
  "width": z.number().gt(0.0).max(1.0),
  "height": z.number().gt(0.0).max(1.0),
}).strict(),
  "hud_series_image_rect": z.object({
  "x": z.number().min(0.0).max(1.0),
  "y": z.number().min(0.0).max(1.0),
  "width": z.number().gt(0.0).max(1.0),
  "height": z.number().gt(0.0).max(1.0),
}).strict(),
  "hud_study_date_rect": z.object({
  "x": z.number().min(0.0).max(1.0),
  "y": z.number().min(0.0).max(1.0),
  "width": z.number().gt(0.0).max(1.0),
  "height": z.number().gt(0.0).max(1.0),
}).strict(),
  "hud_orientation_left_rect": z.object({
  "x": z.number().min(0.0).max(1.0),
  "y": z.number().min(0.0).max(1.0),
  "width": z.number().gt(0.0).max(1.0),
  "height": z.number().gt(0.0).max(1.0),
}).strict().nullable().optional(),
  "hud_orientation_right_rect": z.object({
  "x": z.number().min(0.0).max(1.0),
  "y": z.number().min(0.0).max(1.0),
  "width": z.number().gt(0.0).max(1.0),
  "height": z.number().gt(0.0).max(1.0),
}).strict().nullable().optional(),
  "phi_redaction_rects": z.array(z.object({
  "x": z.number().min(0.0).max(1.0),
  "y": z.number().min(0.0).max(1.0),
  "width": z.number().gt(0.0).max(1.0),
  "height": z.number().gt(0.0).max(1.0),
}).strict()).optional(),
}).strict()).min(1),
}).strict();
export type CalibrationProfile = z.infer<typeof CalibrationProfileSchema>;

export const UserProfileSchema = z.object({
  "user_id": z.string(),
  "email": z.string(),
  "display_name": z.string(),
  "roles": z.array(z.enum(["super_admin", "demo_presenter", "radiologist", "dataset_curator"])).optional(),
  "active": z.boolean().optional(),
  "preferences": z.object({
  "preferred_length_unit": z.enum(["mm", "cm"]).optional(),
  "decimal_places": z.number().int().min(0).max(2).optional(),
  "citation_format": z.enum(["long", "short"]).optional(),
  "custom_macros": z.record(z.string(), z.string()).optional(),
}).strict().optional(),
  "created_at": z.string().nullable().optional(),
}).strict();
export type UserProfile = z.infer<typeof UserProfileSchema>;

export const PairingTokenSchema = z.object({
  "code": z.string().min(6).max(16),
  "user_id": z.string(),
  "workstation_label": z.string().optional(),
  "expires_at": z.string(),
  "used": z.boolean().optional(),
  "revoked": z.boolean().optional(),
  "workstation_id": z.string().nullable().optional(),
}).strict();
export type PairingToken = z.infer<typeof PairingTokenSchema>;

export const ReportTemplateSchema = z.object({
  "template_id": z.string(),
  "name": z.string(),
  "modality_id": z.string().optional(),
  "version": z.string().optional(),
  "sections": z.array(z.object({
  "section_key": z.string(),
  "title": z.string(),
  "default_normal_text": z.string(),
  "placeholder_tag": z.string(),
  "order": z.number().int().min(0),
}).strict()).min(1),
  "macros": z.array(z.object({
  "macro_id": z.string(),
  "trigger_phrase": z.string(),
  "hotkey": z.string().nullable().optional(),
  "action": z.enum(["fill_normal_unannotated", "insert_section_text", "insert_last_caliper"]),
  "target_section_key": z.string().nullable().optional(),
  "text_body": z.string().nullable().optional(),
}).strict()).optional(),
}).strict();
export type ReportTemplate = z.infer<typeof ReportTemplateSchema>;

export const MeasurementTokenNodeSchema = z.object({
  "token_id": z.string().optional(),
  "marking_id": z.string(),
  "prior_marking_id": z.string().nullable().optional(),
  "raw_ocr": z.string(),
  "canonical_mm": z.number().nullable().optional(),
  "display_text": z.string(),
  "series_number": z.number().int().nullable().optional(),
  "image_number": z.number().int().nullable().optional(),
  "quadrant": z.enum(["top_left", "top_right", "bottom_left", "bottom_right", "primary"]).optional(),
  "citation_text": z.string(),
  "delta_summary": z.string().nullable().optional(),
  "qa_status": z.enum(["clean", "warning", "soft_notice", "resolved"]).optional(),
}).strict();
export type MeasurementTokenNode = z.infer<typeof MeasurementTokenNodeSchema>;

export const ReportDocumentSchema = z.object({
  "report_id": z.string().optional(),
  "session_id": z.string(),
  "template_id": z.string(),
  "modality_id": z.string().optional(),
  "author_user_id": z.string(),
  "section_contents": z.record(z.string(), z.string()).optional(),
  "tokens": z.array(z.object({
  "token_id": z.string().optional(),
  "marking_id": z.string(),
  "prior_marking_id": z.string().nullable().optional(),
  "raw_ocr": z.string(),
  "canonical_mm": z.number().nullable().optional(),
  "display_text": z.string(),
  "series_number": z.number().int().nullable().optional(),
  "image_number": z.number().int().nullable().optional(),
  "quadrant": z.enum(["top_left", "top_right", "bottom_left", "bottom_right", "primary"]).optional(),
  "citation_text": z.string(),
  "delta_summary": z.string().nullable().optional(),
  "qa_status": z.enum(["clean", "warning", "soft_notice", "resolved"]).optional(),
}).strict()).optional(),
  "signed_off": z.boolean().optional(),
  "signed_off_at": z.string().nullable().optional(),
  "updated_at": z.string().nullable().optional(),
}).strict();
export type ReportDocument = z.infer<typeof ReportDocumentSchema>;

export const SessionSchema = z.object({
  "session_id": z.string().optional(),
  "radiologist_user_id": z.string(),
  "workstation_id": z.string().nullable().optional(),
  "modality_id": z.string().optional(),
  "template_id": z.string().optional(),
  "demo_case_id": z.string().nullable().optional(),
  "prior_study_id": z.string().nullable().optional(),
  "status": z.enum(["active", "paused", "signed_off", "archived"]).optional(),
  "unlinked_marking_queue": z.array(z.string()).optional(),
  "created_at": z.string().nullable().optional(),
  "updated_at": z.string().nullable().optional(),
}).strict();
export type Session = z.infer<typeof SessionSchema>;

export const SuggestionRecordSchema = z.object({
  "suggestion_id": z.string().optional(),
  "category": z.enum(["workflow", "templates", "priors_upload", "calibration", "qa_rules", "other"]).optional(),
  "title": z.string().min(3).max(160),
  "description": z.string().min(5).max(4000),
  "submitted_by": z.string(),
  "page_context": z.string().max(120).nullable().optional(),
  "status": z.enum(["submitted", "reviewed", "planned"]).optional(),
  "created_at": z.string().nullable().optional(),
}).strict();
export type SuggestionRecord = z.infer<typeof SuggestionRecordSchema>;

export const DictationTranscriptEventSchema = z.object({
  "event_id": z.string().optional(),
  "schema_version": z.string().optional(),
  "event_type": z.enum(["dictation.interim", "dictation.final"]).optional(),
  "session_id": z.string().min(1),
  "workstation_id": z.string().min(1),
  "sequence_num": z.number().int().min(0),
  "client_ts_ms": z.number().int().min(0).optional(),
  "server_ts_ms": z.number().int().min(0).nullable().optional(),
  "transcript_id": z.string().optional(),
  "text": z.string(),
  "is_final": z.boolean().optional(),
  "audio_duration_sec": z.number().min(0.0).optional(),
  "provider": z.enum(["cloud_stt_v2", "mock_stt", "keyboard_fallback"]).optional(),
  "bound_marking_ids": z.array(z.string()).optional(),
  "requires_disambiguation": z.boolean().optional(),
  "candidate_marking_ids": z.array(z.string()).optional(),
}).strict();
export type DictationTranscriptEvent = z.infer<typeof DictationTranscriptEventSchema>;

export const UsageTelemetryEventSchema = z.object({
  "usage_id": z.string().optional(),
  "session_id": z.string().nullable().optional(),
  "provider": z.enum(["vertex_gemini", "cloud_stt_v2"]),
  "model_name": z.string(),
  "input_tokens": z.number().int().min(0).optional(),
  "output_tokens": z.number().int().min(0).optional(),
  "audio_seconds": z.number().min(0.0).optional(),
  "estimated_cost_usd": z.number().min(0.0).optional(),
  "recorded_at": z.string().nullable().optional(),
}).strict();
export type UsageTelemetryEvent = z.infer<typeof UsageTelemetryEventSchema>;

export const AuditLogEntrySchema = z.object({
  "entry_id": z.string().optional(),
  "timestamp": z.string(),
  "actor_user_id": z.string(),
  "actor_roles": z.array(z.enum(["super_admin", "demo_presenter", "radiologist", "dataset_curator"])).optional(),
  "action": z.string(),
  "session_id": z.string().nullable().optional(),
  "workstation_id": z.string().nullable().optional(),
  "ai_enabled_at_event": z.boolean().optional(),
  "details": z.record(z.string(), z.unknown()).optional(),
}).strict();
export type AuditLogEntry = z.infer<typeof AuditLogEntrySchema>;

export const DemoCasePresetSchema = z.object({
  "case_id": z.string(),
  "title": z.string(),
  "description": z.string(),
  "modality_id": z.string().optional(),
  "template_id": z.string().optional(),
  "current_study_date": z.string(),
  "prior_study_id": z.string(),
  "prior_study_date": z.string(),
  "prior_report_summary": z.string(),
  "prior_markings": z.array(z.object({
  "prior_marking_id": z.string().optional(),
  "event_type": z.enum(["prior.finding_indexed", "prior.finding_verified"]).optional(),
  "study_id": z.string().min(1),
  "study_date": z.string(),
  "modality": z.string().optional(),
  "anatomy_section": z.string().nullable().optional(),
  "series_number": z.number().int().min(0).nullable().optional(),
  "image_number": z.number().int().min(0).nullable().optional(),
  "primitive_type": z.enum(["linear_caliper", "bidirectional_caliper", "roi_polygon_or_ellipse", "arrow_pointer", "text_callout"]).optional(),
  "measurement": z.object({
  "raw_text": z.string().min(1),
  "display_value": z.number().nullable().optional(),
  "display_unit": z.enum(["mm", "cm", "mm2", "cm2", "HU", "deg", "cm/s", "ratio"]).nullable().optional(),
  "canonical_mm": z.number().min(0.0).nullable().optional(),
  "long_axis_mm": z.number().min(0.0).nullable().optional(),
  "short_axis_mm": z.number().min(0.0).nullable().optional(),
  "mean_diameter_mm": z.number().min(0.0).nullable().optional(),
  "area_mm2": z.number().min(0.0).nullable().optional(),
  "mean_hu": z.number().nullable().optional(),
  "min_hu": z.number().nullable().optional(),
  "max_hu": z.number().nullable().optional(),
  "confidence": z.number().min(0.0).max(1.0).optional(),
}).strict(),
  "user_label": z.string().nullable().optional(),
  "source_artifact_uri": z.string().nullable().optional(),
  "extraction_method": z.enum(["dicom_sr", "dicom_gsps", "gemini_ocr", "manual_entry"]).optional(),
  "verified": z.boolean().optional(),
  "verified_by": z.string().nullable().optional(),
  "verified_at": z.string().nullable().optional(),
}).strict()).optional(),
  "scripted_demo_steps": z.array(z.string()).optional(),
}).strict();
export type DemoCasePreset = z.infer<typeof DemoCasePresetSchema>;
