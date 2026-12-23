import type {
  ClinicalTemplate,
  CriticalCommunicationLog,
  FieldState,
  PatientContext,
  PriorComparisonEntry,
  StyleProfile,
} from "./types";

export interface RenderedReportLine {
  line_id: string;
  text: string;
  is_header: boolean;
  is_abnormal: boolean;
  source_utterance_ids: string[];
}

function fmtHeader(title: string, style: StyleProfile): string {
  return style.section_header_case === "UPPER" ? title.toUpperCase() : title;
}

export function renderPlainTextReport(
  template: ClinicalTemplate,
  fields: Record<string, FieldState>,
  style: StyleProfile,
  patient: PatientContext,
  criticalComms: CriticalCommunicationLog[],
  priorComparisons: PriorComparisonEntry[] = []
): { plainText: string; lines: RenderedReportLine[] } {
  const lines: RenderedReportLine[] = [];
  const push = (
    line_id: string,
    text: string,
    is_header = false,
    is_abnormal = false,
    source_utterance_ids: string[] = []
  ) => lines.push({ line_id, text, is_header, is_abnormal, source_utterance_ids });

  push("hdr_exam", `${fmtHeader("EXAM", style)}: ${template.name}`, true);
  push("hdr_meta", `ACCESSION: ${patient.accession_number} | PATIENT: ${patient.patient_sex}, ${patient.patient_age}y`);
  push("hdr_ind", `${fmtHeader("CLINICAL INDICATION", style)}: ${patient.indication_override?.trim() || template.indication_default}`);
  push("hdr_tech", `${fmtHeader("TECHNIQUE", style)}: ${template.technique_default}`);
  const activeComparisons = priorComparisons.filter((c) => c.included);
  const cmpText =
    activeComparisons.length > 0
      ? `${fmtHeader("COMPARISON", style)}: ${activeComparisons.map((c) => `${c.exam_name} dated ${c.date_of_service}`).join("; ")}.`
      : patient.comparison_enabled && patient.prior_study
        ? `${fmtHeader("COMPARISON", style)}: ${patient.prior_study.modality} dated ${patient.prior_study.study_date}.`
        : `${fmtHeader("COMPARISON", style)}: None.`;
  push("hdr_cmp", cmpText);

  push("hdr_findings", `\n${fmtHeader("FINDINGS", style)}:`, true);
  let abdomenStarted = false;
  let pelvisStarted = false;
  for (const f of template.fields) {
    if (f.field_id === "impression") continue;
    if (template.template_id === "mri_abdomen_pelvis") {
      if (!abdomenStarted && f.field_id === "liver") {
        abdomenStarted = true;
        push("hdr_abdomen", `\n${fmtHeader("ABDOMEN", style)}:`, true);
      }
      if (!pelvisStarted && f.field_id === "reproductive") {
        pelvisStarted = true;
        push("hdr_pelvis", `\n${fmtHeader("PELVIS", style)}:`, true);
      }
    }
    const st = fields[f.field_id];
    push(
      `fld_${f.field_id}`,
      `${f.label}: ${st?.text ?? f.default_normal}`,
      false,
      Boolean(st?.is_abnormal),
      st?.source_utterance_ids ?? []
    );
  }

  push("hdr_imp", `\n${fmtHeader("IMPRESSION", style)}:`, true);
  const imp = fields["impression"];
  const rawImp = imp?.text ?? "No acute abnormality.";
  const parts = rawImp.split(/\n+/).map((p) => p.trim()).filter(Boolean);
  parts.forEach((p, idx) => {
    const clean = p.replace(/^(?:\d+[.)]\s*|[-•]\s*)/, "");
    const formatted =
      style.impression_format === "numbered"
        ? `${idx + 1}. ${clean}`
        : style.impression_format === "bulleted"
          ? `- ${clean}`
          : clean;
    push(`imp_${idx + 1}`, formatted, false, Boolean(imp?.is_abnormal), imp?.source_utterance_ids ?? []);
  });

  if (criticalComms.length > 0) {
    push("hdr_crit", `\n${fmtHeader("CRITICAL RESULT COMMUNICATION", style)}:`, true);
    criticalComms.forEach((c, idx) => {
      push(
        `crit_${idx + 1}`,
        `Critical finding (${c.finding_summary}) communicated to ${c.communicated_to} via ${c.method} at ${c.timestamp_iso}.`,
        false,
        true
      );
    });
  }

  return { plainText: lines.map((l) => l.text).join("\n"), lines };
}
