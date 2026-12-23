export type Laterality = "left" | "right" | "bilateral" | "midline" | "unspecified";

export interface ClinicalFieldDef {
  field_id: string;
  label: string;
  default_normal: string;
  anatomy_side: Laterality;
}

export interface ClinicalTemplate {
  template_id: string;
  name: string;
  modality: string;
  loinc_code: string;
  indication_default: string;
  technique_default: string;
  auto_viewport_ocr?: boolean;
  us_vendor?: "GE_LOGIQ_E10" | null;
  fields: ClinicalFieldDef[];
}

export interface DeltaMeasurement {
  value: number;
  unit: "mm" | "cm" | "HU" | "%";
  dimension_label?: string | null;
}

export interface DeltaOp {
  op_id: string;
  action: "upsert" | "append" | "replace" | "clear";
  field_id: string;
  value: string;
  laterality: Laterality;
  measurements: DeltaMeasurement[];
  is_negated: boolean;
  target_op_id?: string | null;
  acr_critical_cue?: string | null;
}

export interface FieldState {
  field_id: string;
  text: string;
  is_abnormal: boolean;
  is_modified: boolean;
  laterality: Laterality;
  measurements: DeltaMeasurement[];
  source_utterance_ids: string[];
  provenance_badge?: string | null;
}

export interface TranscriptUtterance {
  utterance_id: string;
  text: string;
  timestamp_ms: number;
  source:
    | "mic_pcm"
    | "text_input"
    | "sample_case"
    | "voice_macro"
    | "prior_compare"
    | "guideline_insert"
    | "pacs_us_table"
    | "pacs_prior_hud";
  is_fast_command: boolean;
  command_action?: string | null;
  total_ms: number;
}

export interface TrackedPriorLesion {
  lesion_id: string;
  label: string;
  field_id: string;
  size_mm: number;
  laterality: Laterality;
  prior_marking_id?: string | null;
}

export interface PriorStudySummary {
  study_date: string;
  modality: string;
  summary: string;
  tracked_lesions: TrackedPriorLesion[];
}

export interface PatientContext {
  accession_number: string;
  patient_sex: "M" | "F" | "U";
  patient_age: number;
  comparison_enabled: boolean;
  indication_override?: string | null;
  prior_study?: PriorStudySummary | null;
}

export interface ExamScheduleItem {
  schedule_id: string;
  scheduled_time: string;
  accession_number: string;
  patient_label: string;
  patient_sex: "M" | "F" | "U";
  patient_age: number;
  modality: string;
  exam_name: string;
  template_id: string;
  indication: string;
  prior_date?: string | null;
  prior_summary?: string | null;
}

export interface ClinicalVoiceMacro {
  macro_id: string;
  trigger_phrase: string;
  label: string;
  field_id: string;
  text: string;
  laterality: Laterality;
  is_abnormal: boolean;
  modalities: string[];
}

export interface FewShotStyleExample {
  narrative: string;
  field_id: string;
  formatted_value: string;
}

export interface StyleProfile {
  profile_id: string;
  radiologist_name: string;
  modality: "ALL" | "XR" | "CT" | "MRI" | "CT_CAP" | "US";
  unit_rule: "mm_under_10_cm_over" | "always_mm" | "always_cm";
  us_decimal_places?: number;
  us_volume_unit?: "mL" | "cc";
  comparison_date_format?: "MM/DD/YYYY" | "YYYY-MM-DD" | "Month DD, YYYY";
  impression_format: "numbered" | "bulleted" | "prose";
  section_header_case: "UPPER" | "Title";
  phrasing_rules: string[];
  hardcoded_replacements?: Record<string, string>;
  few_shot_examples: FewShotStyleExample[];
}

export interface SafetyFlag {
  flag_id: string;
  code: "LATERALITY_CONFLICT" | "MEASUREMENT_UNGROUNDED" | "ACR_CRITICAL_FINDING" | "PLAUSIBILITY_WARNING";
  severity: "warning" | "critical";
  field_id: string;
  message: string;
  spoken_laterality?: Laterality | null;
  target_laterality?: Laterality | null;
  decision_probability?: number | null;
  resolved: boolean;
  resolution_action?: string | null;
}

export interface GuidelineRecommendation {
  guideline_id: string;
  guideline_name: string;
  citation_source: string;
  trigger_field_id: string;
  trigger_finding: string;
  recommendation_text: string;
  applied: boolean;
}

export interface ParityIssue {
  issue_id: string;
  code: "FINDING_MISSING_FROM_IMPRESSION" | "SEX_ANATOMY_MISMATCH" | "CONTRAST_METADATA_INCOMPLETE";
  severity: "warning" | "critical";
  field_id?: string | null;
  message: string;
}

export interface CriticalCommunicationLog {
  log_id: string;
  communicated_to: string;
  method: "Phone" | "Secure Chat" | "In Person";
  timestamp_iso: string;
  finding_summary: string;
}

export interface LatencyMetrics {
  vad_ms: number;
  stage1_asr_ms: number;
  stage2_router_ms: number;
  decisions_ms: number;
  safety_render_ms: number;
  total_e2e_ms: number;
  prompt_tokens: number;
  output_tokens: number;
  cached_tokens: number;
  model_used: string;
}

export interface DeIdRedactionResult {
  provider: string;
  original_count: number;
  redacted_entities: Array<{ info_type: string; count: number }>;
  previews: Array<{ doc_index: number; scrubbed_text: string }>;
}

export interface USMeasurementRow {
  raw_label: string;
  canonical_key: string;
  value: number;
  unit: "cm" | "mm" | "mL" | "cc" | "cm/s" | "bpm" | "ratio";
  method?: string | null;
  page_number: number;
  source: "ge_logiq_e10_ocr" | "tech_worksheet" | "dicom_sr";
}

export interface USDiscrepancyFlag {
  flag_id: string;
  organ_key: string;
  field_id: string;
  kind: "ellipsoid_math" | "worksheet_mismatch" | "plausibility";
  message: string;
  scanner_value?: string | null;
  comparison_value?: string | null;
  resolved: boolean;
}

export interface PriorComparisonEntry {
  comparison_id: string;
  exam_name: string;
  date_of_service: string;
  modality?: string | null;
  monitor_id?: string | null;
  source: "pacs_hud" | "worklist" | "manual";
  included: boolean;
}

export interface FieldDiffItem {
  field_id: string;
  initial_text: string;
  final_text: string;
  edit_type: "phrasing" | "rounding" | "unit" | "structure" | "addition";
}

export interface ReportDiffRecord {
  diff_id: string;
  session_id: string;
  radiologist_id: string;
  template_id: string;
  modality: string;
  signed_at?: string | null;
  field_diffs: FieldDiffItem[];
}

export interface RuleProposal {
  proposal_id: string;
  cadence: "weekly" | "monthly" | "quarterly";
  scope: "user" | "practice";
  radiologist_id?: string | null;
  template_id?: string | null;
  modality: string;
  field_id?: string | null;
  rule_kind: "phrasing_replace" | "rounding_unit" | "sub_template" | "template_baseline" | "hygiene_archive";
  title: string;
  before_example: string;
  after_example: string;
  occurrence_count: number;
  consistency_pct: number;
  contributing_users: string[];
  status: "pending_review" | "approved" | "dismissed" | "rolled_back";
  created_at?: string | null;
  resolved_at?: string | null;
  resolved_by?: string | null;
}

export interface SessionSyncPayload {
  type: "state_sync";
  sessionId: string;
  templateId: string;
  patientContext: PatientContext;
  styleProfile: StyleProfile;
  fields: Record<string, FieldState>;
  utterances: TranscriptUtterance[];
  safetyFlags: SafetyFlag[];
  guidelines: GuidelineRecommendation[];
  macros: ClinicalVoiceMacro[];
  parityIssues: ParityIssue[];
  criticalComms: CriticalCommunicationLog[];
  usMeasurements?: USMeasurementRow[];
  usPagesCaptured?: number[];
  usTotalPages?: number;
  usDiscrepancies?: USDiscrepancyFlag[];
  priorComparisons?: PriorComparisonEntry[];
  crossPatientWarning?: string | null;
  draftedImpression: string | null;
  canUndo: boolean;
  lastMetrics: LatencyMetrics | null;
  activeMonitors: string[];
  cdsAssistEnabled: boolean;
}
