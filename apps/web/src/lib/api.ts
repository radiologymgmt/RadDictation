/**
 * Typed REST client for RadScribe Cloud Orchestrator.
 * Sends Firebase/Identity Platform JWT (or local dev role headers when emulators active).
 */

export const ORCHESTRATOR_URL =
  process.env.NEXT_PUBLIC_ORCHESTRATOR_URL || "";

export type UserRole =
  | "super_admin"
  | "demo_presenter"
  | "radiologist"
  | "dataset_curator";

export interface CurrentUserDto {
  user_id: string;
  email: string;
  display_name: string;
  roles: UserRole[];
  is_admin: boolean;
  auth_source: "iap" | "device_token" | "oidc_scheduler" | "firebase_jwt" | "dev_bypass";
}

export interface RuntimeFlagsEnvelope {
  flags: {
    ai_enabled: boolean;
    ai_enabled_until: string | null;
    auto_shutoff_minutes: number;
    cds_assist_enabled?: boolean;
    active_modality: string;
    updated_by: string;
    updated_at: string | null;
  };
  effective_enabled: boolean;
  reason: string;
  remaining_seconds: number;
}

export interface SpendTelemetry {
  gemini_input_tokens: number;
  gemini_output_tokens: number;
  stt_audio_minutes: number;
  estimated_total_usd: number;
  event_count: number;
}

export interface MeasurementPayload {
  raw_text: string;
  display_value?: number | null;
  display_unit?: string | null;
  canonical_mm?: number | null;
  long_axis_mm?: number | null;
  short_axis_mm?: number | null;
  mean_diameter_mm?: number | null;
  area_mm2?: number | null;
  mean_hu?: number | null;
  confidence?: number;
}

export interface MarkingEventDto {
  event_id: string;
  event_type: "marking.created" | "marking.updated" | "marking.deleted";
  session_id: string;
  workstation_id: string;
  sequence_num: number;
  client_ts_ms: number;
  marking_id: string;
  monitor_id?: string | null;
  display_label?: string | null;
  quadrant: string;
  primitive_type: string;
  measurement?: MeasurementPayload | null;
  user_label?: string | null;
  hud: {
    series_number?: number | null;
    image_number?: number | null;
    study_date?: string | null;
    study_context: "CURRENT" | "PRIOR" | "UNKNOWN";
    orientation_tags?: {
      left_edge?: string | null;
      right_edge?: string | null;
    };
  };
  estimated_side: "left" | "right" | "midline" | "unknown";
  ocr_latency_ms?: number | null;
  cited_in_report: boolean;
  linked_prior_id?: string | null;
}

export interface PriorMarkingDto {
  prior_marking_id: string;
  study_id: string;
  study_date: string;
  modality: string;
  anatomy_section?: string | null;
  series_number?: number | null;
  image_number?: number | null;
  primitive_type: string;
  measurement: MeasurementPayload;
  user_label?: string | null;
  extraction_method: "dicom_sr" | "dicom_gsps" | "gemini_ocr" | "manual_entry";
  verified: boolean;
  verified_by?: string | null;
  verified_at?: string | null;
}

export interface QAFlagDto {
  flag_id: string;
  rule_type: string;
  severity: "warning" | "soft_notice";
  marking_id?: string | null;
  message: string;
  dictated_text?: string | null;
  caliper_display?: string | null;
  resolution: "pending" | "accept_caliper" | "keep_dictated" | "dismissed";
}

export interface ReportSectionDto {
  section_key: string;
  title: string;
  default_normal_text: string;
  placeholder_tag: string;
  order: number;
}

export interface ReportTemplateDto {
  template_id: string;
  name: string;
  modality_id: string;
  version: string;
  sections: ReportSectionDto[];
  macros: Array<{
    macro_id: string;
    trigger_phrase: string;
    hotkey?: string | null;
    action: string;
    target_section_key?: string | null;
    text_body?: string | null;
  }>;
}

export interface LongitudinalDeltaDto {
  current_marking_id: string;
  prior_marking_id: string;
  prior_study_date: string;
  metric: string;
  current_value: number;
  prior_value: number;
  unit: string;
  abs_delta: number;
  pct_delta: number | null;
  is_previously_unmeasured: boolean;
  formatted_citation: string;
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
  devUser = "admin_demo"
): Promise<T> {
  const headers = new Headers(init.headers || {});
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  headers.set("X-Dev-User", devUser);

  const res = await fetch(`${ORCHESTRATOR_URL}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`API ${res.status} ${path}: ${body}`);
  }
  return (await res.json()) as T;
}
