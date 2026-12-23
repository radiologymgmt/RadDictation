import type { ExamScheduleItem } from "./types";

export const SAMPLE_SCHEDULE_CSV = `scheduled_time,accession_number,patient_label,patient_sex,patient_age,modality,exam_name,indication,prior_date,prior_summary
08:15,RAD-2026-10482,Case 01 (F 62y),F,62,CT_CAP,CT Chest Abdomen Pelvis w/ Contrast,Oncologic staging and RUL pulmonary nodule surveillance,2025-06-14,Prior 14.2 mm RUL nodule and 21.4 mm Segment VII hepatic cyst
08:30,RAD-2026-10495,Case 02 (M 54y),M,54,CT,CT Pulmonary Angiography (Chest PE),Acute dyspnea and tachycardia; rule out PE,,
08:45,RAD-2026-10508,Case 03 (F 49y),F,49,MRI,MRI Abdomen and Pelvis w/wo Contrast,Characterize incidental hepatic lesion,2025-09-20,Prior ultrasound showed 2 cm echogenic liver lesion
09:00,RAD-2026-10521,Case 04 (M 71y),M,71,MRI,MRI Brain w/wo Contrast,Acute left facial droop and dysarthria,,
09:15,RAD-2026-10539,Case 05 (F 34y),F,34,CT,CT Abdomen and Pelvis w/ Contrast,Right lower quadrant abdominal pain; rule out appendicitis,,
09:30,RAD-2026-10554,Case 06 (M 67y),M,67,XR,Chest Radiograph PA and Lateral,Productive cough and fever; evaluate for pneumonia,2026-01-12,Clear lungs on prior radiograph`;

export function inferTemplateId(modality: string, examName: string): string {
  const m = modality.toUpperCase().trim();
  const n = examName.toLowerCase();
  if (m === "US" || /\bus\b/.test(n) || n.includes("ultrasound") || n.includes("sonogram") || n.includes("doppler")) {
    if (n.includes("carotid")) return "us_carotid_doppler";
    if (n.includes("thyroid") || n.includes("parathyroid") || n.includes("neck")) return "us_thyroid";
    if (n.includes("dvt") || n.includes("venous") || n.includes("lower ext") || n.includes("upper ext")) return "us_venous_dvt";
    if (n.includes("scrot") || n.includes("testic")) return "us_scrotal";
    if (n.includes("ob") || n.includes("obstet") || n.includes("biometry") || n.includes("fetal") || n.includes("pregnan")) return "us_ob_biometry";
    if (n.includes("pelv") || n.includes("transvag") || n.includes("uter") || n.includes("ovar")) return "us_pelvis_complete";
    if (n.includes("renal") || n.includes("kidney") || n.includes("bladder") || n.includes("retroperit")) return "us_renal_bladder";
    if (n.includes("limited") || n.includes("ruq") || n.includes("right upper")) return "us_abdomen_limited";
    return "us_abdomen_complete";
  }
  if (/\bpe\b/.test(n) || n.includes("pulmonary angiog") || n.includes("cta chest")) return "ct_chest_pe";
  if (m === "MRI" && (n.includes("brain") || n.includes("head"))) return "mri_brain";
  if (m === "MRI" && (n.includes("abdomen") || n.includes("pelvis") || n.includes("liver"))) return "mri_abdomen_pelvis";
  if (m === "XR" || m === "CR" || m === "DX" || n.includes("x-ray") || n.includes("radiograph") || /\bcxr\b/.test(n)) return "chest_xray";
  if ((n.includes("chest") && n.includes("abdomen")) || /\bcap\b/.test(n)) return "ct_cap_default";
  if (n.includes("abdomen") || n.includes("pelvis")) return "ct_abdomen_pelvis";
  return "ct_cap_default";
}

function splitCsvLine(line: string): string[] {
  const out: string[] = [];
  let cur = "";
  let inQuotes = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === '"') {
      if (inQuotes && line[i + 1] === '"') {
        cur += '"';
        i++;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (ch === "," && !inQuotes) {
      out.push(cur.trim());
      cur = "";
    } else {
      cur += ch;
    }
  }
  out.push(cur.trim());
  return out;
}

export function parseExamScheduleCsv(csvText: string): { items: ExamScheduleItem[]; warnings: string[] } {
  const warnings: string[] = [];
  const rawLines = csvText
    .replace(/\r\n/g, "\n")
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean);
  if (rawLines.length < 2) {
    return { items: [], warnings: ["CSV must contain a header row and at least one exam row."] };
  }

  const headers = splitCsvLine(rawLines[0]).map((h) => h.toLowerCase().replace(/[^a-z0-9_]/g, "_"));
  const col = (row: string[], ...names: string[]) => {
    for (const n of names) {
      const idx = headers.indexOf(n);
      if (idx >= 0 && row[idx] !== undefined) return row[idx];
    }
    return "";
  };

  const items: ExamScheduleItem[] = [];
  for (let i = 1; i < rawLines.length; i++) {
    const row = splitCsvLine(rawLines[i]);
    const examName = col(row, "exam_name", "exam", "procedure", "study_description");
    if (!examName) {
      warnings.push(`Row ${i + 1} skipped: missing exam_name.`);
      continue;
    }
    const modality = (col(row, "modality", "mod") || "CT_CAP").toUpperCase();
    const rawSex = (col(row, "patient_sex", "sex") || "U").toUpperCase();
    const sex: "M" | "F" | "U" = rawSex === "M" || rawSex === "F" ? rawSex : "U";
    const age = Math.max(0, Math.min(120, Number(col(row, "patient_age", "age")) || 50));
    const accession = col(row, "accession_number", "accession", "acc") || `RAD-2026-${10600 + i}`;
    const explicitTpl = col(row, "template_id");

    items.push({
      schedule_id: `sched_${i}_${accession}`,
      scheduled_time: col(row, "scheduled_time", "time") || "08:00",
      accession_number: accession,
      patient_label: col(row, "patient_label", "patient") || `Exam ${i} (${sex} ${age}y)`,
      patient_sex: sex,
      patient_age: age,
      modality,
      exam_name: examName,
      template_id: explicitTpl || inferTemplateId(modality, examName),
      indication: col(row, "indication", "reason", "clinical_history") || "Clinical evaluation.",
      prior_date: col(row, "prior_date") || null,
      prior_summary: col(row, "prior_summary") || null,
    });
  }
  return { items, warnings };
}

export const DEFAULT_EXAM_SCHEDULE: ExamScheduleItem[] = parseExamScheduleCsv(SAMPLE_SCHEDULE_CSV).items;
