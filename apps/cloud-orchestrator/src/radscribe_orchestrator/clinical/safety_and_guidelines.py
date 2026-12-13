"""Deterministic fast-path voice commands, post-LLM safety validation, pre-sign parity, and ACR/Fleischner guidelines."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from radscribe_schemas import (
    DeltaOp,
    FieldState,
    GuidelineRecommendation,
    Laterality,
    ParityIssue,
    ParityIssueCode,
    PatientContext,
    SafetyFlag,
    SafetyFlagCode,
    SafetySeverity,
    StyleProfile,
)

from .templates import ClinicalTemplateDef

WORD_NUMBERS: dict[str, str] = {
    "zero": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
}

CRITICAL_REGEXES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:tension\s+)?pneumothorax\b", re.IGNORECASE), "Pneumothorax"),
    (re.compile(r"\b(?:acute\s+|saddle\s+)?pulmonary\s+embol(?:ism|us)\b", re.IGNORECASE), "Acute Pulmonary Embolism"),
    (re.compile(r"\baortic\s+dissection\b|\bruptured\s+(?:abdominal\s+)?aortic\s+aneurysm\b", re.IGNORECASE), "Acute Aortic Catastrophe"),
    (re.compile(r"\bintracranial\s+hemorrhage\b|\bsubdural\s+hematoma\b|\bmidline\s+shift\b|\bherniation\b", re.IGNORECASE), "Acute Intracranial Hemorrhage / Mass Effect"),
    (re.compile(r"\bpneumoperitoneum\b|\bfree\s+intraperitoneal\s+air\b|\bviscus\s+perforation\b", re.IGNORECASE), "Pneumoperitoneum / Perforation"),
    (re.compile(r"\bacute\s+appendicitis\b|\bischemic\s+bowel\b|\bclosed[- ]loop\s+obstruction\b", re.IGNORECASE), "Acute Surgical Abdomen"),
    (re.compile(r"\bectopic\s+pregnancy\b|\bovarian\s+torsion\b|\btesticular\s+torsion\b", re.IGNORECASE), "Acute Pelvic Emergency"),
]

NEGATION_PREFIX_RE = re.compile(
    r"\b(?:no|without|negative\s+for|absent|no\s+evidence\s+of|ruled\s+out|excludes?)\s+(?:acute\s+|large\s+|significant\s+)?",
    re.IGNORECASE,
)

KEY_CONCEPT_STEMS: list[str] = [
    "nodule",
    "mass",
    "lesion",
    "cyst",
    "embol",
    "pneumothorax",
    "effusion",
    "consolidat",
    "infarct",
    "hemorrhage",
    "appendic",
    "hydronephrosis",
    "fracture",
    "dissection",
    "aneurysm",
    "stenosis",
    "obstruction",
    "pneumoperitoneum",
    "steatosis",
    "cholelithiasis",
    "adenoma",
]

FEMALE_ONLY_RE = re.compile(r"\b(uterus|uterine|endometri\w*|ovary|ovarian|adnexa\w*|cervix|cervical\s+os|fibroid)\b", re.IGNORECASE)
MALE_ONLY_RE = re.compile(r"\b(prostate|prostatic|seminal\s+vesicle|testis|testicular|scrotal|epididym\w*)\b", re.IGNORECASE)


@dataclass(frozen=True)
class FastCommandMatch:
    action: str  # undo | clear_section | insert_normal | draft_impression | accept_impression | dismiss_impression | compare_prior | insert_guideline | apply_macro
    argument: Optional[str] = None


def parse_fast_command(text: str) -> Optional[FastCommandMatch]:
    """Deterministic <10ms voice command interceptor bypassing LLM calls."""
    cleaned = re.sub(r"[.!?]+$", "", text.strip()).strip()
    low = re.sub(r"\s+", " ", cleaned.lower())

    if low in ("scratch that", "undo", "undo last", "revert last", "delete last", "take that back"):
        return FastCommandMatch(action="undo")

    if low in (
        "insert normal",
        "all normal",
        "insert normal template",
        "insert normal ct cap",
        "fill normal",
        "normal template",
        "normal exam",
        "reset template",
        "reset report",
        "clear all",
        "clear report",
    ):
        return FastCommandMatch(action="insert_normal")

    if (
        re.match(
            r"^(?:please\s+)?(?:create|draft|generate|make|build|write|summarize|synthesize|auto|finalize|populate)\s+"
            r"(?:an?\s+|the\s+|my\s+|report\s+)?impression(?:\s+(?:from|for)\s+(?:the\s+)?report)?$",
            low,
        )
        or low in ("impression please", "impression from report", "auto impression")
    ):
        return FastCommandMatch(action="draft_impression")

    if re.match(r"^(?:please\s+)?(?:accept|apply|approve|insert|use|keep|confirm)\s+(?:the\s+|drafted\s+)?impression(?:\s+draft)?$", low):
        return FastCommandMatch(action="accept_impression")

    if re.match(r"^(?:please\s+)?(?:dismiss|cancel|reject|discard)\s+(?:the\s+|drafted\s+)?impression(?:\s+draft)?$", low):
        return FastCommandMatch(action="dismiss_impression")

    if low in ("compare to prior", "compare prior", "compare with prior", "interval comparison", "compare to previous", "compare previous"):
        return FastCommandMatch(action="compare_prior")

    if low in ("insert follow-up", "insert follow up", "insert guideline", "apply guideline", "add follow-up", "add follow up", "add guideline"):
        return FastCommandMatch(action="insert_guideline")

    m_clear = re.match(r"^(?:clear|reset)\s+(.+)$", low)
    if m_clear:
        return FastCommandMatch(action="clear_section", argument=m_clear.group(1).strip())

    m_macro = re.match(r"^(?:macro|insert\s+macro|subtemplate|sub-template|sub\s+template)\s+(.+)$", low)
    if m_macro:
        return FastCommandMatch(action="apply_macro", argument=m_macro.group(1).strip())

    return None


def _normalize_transcript_numbers(transcript: str) -> str:
    out = transcript.lower()
    out = re.sub(r"\bpoint\b", ".", out)
    for word, digit in WORD_NUMBERS.items():
        out = re.sub(rf"\b{word}\b", digit, out)
    out = re.sub(r"(\d)\s*\.\s*(\d)", r"\1.\2", out)
    return out


def _detect_laterality(text: str) -> Laterality:
    low = text.lower()
    has_left = bool(re.search(r"\b(left|lul|lll)\b", low))
    has_right = bool(re.search(r"\b(right|rul|rml|rll)\b", low))
    if re.search(r"\bbilateral\b", low) or (has_left and has_right):
        return Laterality.BILATERAL
    if has_left:
        return Laterality.LEFT
    if has_right:
        return Laterality.RIGHT
    if re.search(r"\bmidline\b", low):
        return Laterality.MIDLINE
    return Laterality.UNSPECIFIED


def normalize_measurement_units_in_text(text: str, style_profile: StyleProfile) -> str:
    """Apply radiologist unit preferences deterministically."""
    if style_profile.unit_rule == "always_mm":
        def _cm_to_mm(m: re.Match[str]) -> str:
            val = float(m.group(1)) * 10.0
            return f"{val:.1f} mm" if val % 1 else f"{int(val)} mm"
        return re.sub(r"\b(\d+(?:\.\d+)?)\s*cm\b", _cm_to_mm, text, flags=re.IGNORECASE)

    if style_profile.unit_rule == "always_cm":
        def _mm_to_cm(m: re.Match[str]) -> str:
            val = float(m.group(1)) / 10.0
            return f"{val:.2f} cm".rstrip("0").rstrip(".") + " cm" if False else f"{val:.1f} cm"
        return re.sub(r"\b(\d+(?:\.\d+)?)\s*mm\b", _mm_to_cm, text, flags=re.IGNORECASE)

    # mm_under_10_cm_over: keep <10mm as mm, >=10mm can stay mm when precision matters or convert clean >=10mm
    return text


def detect_critical_findings_deterministic(text: str) -> list[str]:
    """Check non-negated critical finding patterns."""
    hits: list[str] = []
    for pattern, label in CRITICAL_REGEXES:
        for match in pattern.finditer(text):
            window_start = max(0, match.start() - 32)
            prefix = text[window_start : match.start()]
            if NEGATION_PREFIX_RE.search(prefix):
                continue
            if label not in hits:
                hits.append(label)
    return hits


def validate_delta_ops(
    *,
    ops: list[DeltaOp],
    transcript: str,
    template: ClinicalTemplateDef,
    style_profile: StyleProfile,
    cds_assist_enabled: bool,
) -> tuple[list[DeltaOp], list[SafetyFlag]]:
    """Post-LLM deterministic safety validation on routed DeltaOps."""
    flags: list[SafetyFlag] = []
    validated_ops: list[DeltaOp] = []
    field_map = {f.field_id: f for f in template.fields}
    norm_transcript = _normalize_transcript_numbers(transcript)
    spoken_lat = _detect_laterality(transcript)
    spoken_nums = set(re.findall(r"\d+(?:\.\d+)?", norm_transcript))

    for op in ops:
        fdef = field_map.get(op.field_id)
        if fdef is None:
            continue

        new_val = normalize_measurement_units_in_text(op.value, style_profile)
        op_lat = op.laterality if op.laterality != Laterality.UNSPECIFIED else _detect_laterality(new_val)

        # 1. Laterality conflict check (spoken vs. routed output or single-sided organ field)
        if (
            spoken_lat in (Laterality.LEFT, Laterality.RIGHT)
            and op_lat in (Laterality.LEFT, Laterality.RIGHT)
            and spoken_lat != op_lat
        ):
            flags.append(
                SafetyFlag(
                    code=SafetyFlagCode.LATERALITY_CONFLICT,
                    severity=SafetySeverity.WARNING,
                    field_id=op.field_id,
                    message=(
                        f"Laterality conflict in {fdef.label}: spoken '{spoken_lat.value}' "
                        f"but routed field says '{op_lat.value}'."
                    ),
                    spoken_laterality=spoken_lat,
                    target_laterality=op_lat,
                )
            )
        elif (
            spoken_lat in (Laterality.LEFT, Laterality.RIGHT)
            and fdef.anatomy_side in (Laterality.LEFT, Laterality.RIGHT)
            and spoken_lat != fdef.anatomy_side
            and op.field_id not in ("liver_biliary", "spleen_pancreas")
        ):
            flags.append(
                SafetyFlag(
                    code=SafetyFlagCode.LATERALITY_CONFLICT,
                    severity=SafetySeverity.WARNING,
                    field_id=op.field_id,
                    message=f"Spoken side '{spoken_lat.value}' differs from {fdef.label} expected side '{fdef.anatomy_side.value}'.",
                    spoken_laterality=spoken_lat,
                    target_laterality=fdef.anatomy_side,
                )
            )

        # 2. Numeric grounding & plausibility bounds
        for m in op.measurements:
            val_str = f"{m.value:g}"
            alt_mm = f"{m.value * 10:g}" if m.unit == "cm" else f"{m.value / 10:g}"
            if spoken_nums and (val_str not in spoken_nums and alt_mm not in spoken_nums):
                flags.append(
                    SafetyFlag(
                        code=SafetyFlagCode.MEASUREMENT_UNGROUNDED,
                        severity=SafetySeverity.WARNING,
                        field_id=op.field_id,
                        message=f"Measurement '{m.value:g} {m.unit}' in {fdef.label} was not grounded in verbatim transcript.",
                    )
                )
            if (m.unit == "cm" and m.value > 50) or (m.unit == "mm" and m.value > 500):
                flags.append(
                    SafetyFlag(
                        code=SafetyFlagCode.PLAUSIBILITY_WARNING,
                        severity=SafetySeverity.WARNING,
                        field_id=op.field_id,
                        message=f"Implausible measurement '{m.value:g} {m.unit}' in {fdef.label} — verify decimal placement.",
                    )
                )

        # 3. ACR Critical Finding triage (gated behind cds_assist_enabled or explicit cue)
        if cds_assist_enabled:
            crit_hits = detect_critical_findings_deterministic(new_val)
            if op.acr_critical_cue and not op.is_negated and op.acr_critical_cue not in crit_hits:
                crit_hits.append(op.acr_critical_cue)
            for hit in crit_hits:
                flags.append(
                    SafetyFlag(
                        code=SafetyFlagCode.ACR_CRITICAL_FINDING,
                        severity=SafetySeverity.CRITICAL,
                        field_id=op.field_id,
                        message=f"Potential ACR Critical Finding ({hit}) in {fdef.label}. Closed-loop clinician notification recommended.",
                        decision_probability=0.92,
                    )
                )

        validated_ops.append(op.model_copy(update={"value": new_val, "laterality": op_lat}))

    return validated_ops, flags


def evaluate_pre_sign_parity(
    *,
    template: ClinicalTemplateDef,
    fields: dict[str, FieldState],
    patient_context: PatientContext,
) -> list[ParityIssue]:
    """Continuous Pre-Sign Parity & Anatomy Gate (Findings<->Impression, sex/anatomy, contrast)."""
    issues: list[ParityIssue] = []
    imp_state = fields.get("impression")
    imp_text = (imp_state.text if imp_state else "").lower()

    # 1. Findings-to-Impression parity
    for fdef in template.fields:
        if fdef.field_id == "impression":
            continue
        state = fields.get(fdef.field_id)
        if not state or not state.is_abnormal:
            continue
        low_text = state.text.lower()
        stems_in_finding = [s for s in KEY_CONCEPT_STEMS if s in low_text]
        if stems_in_finding and not any(s in imp_text for s in stems_in_finding):
            issues.append(
                ParityIssue(
                    issue_id=f"parity_missing_{fdef.field_id}",
                    code=ParityIssueCode.FINDING_MISSING_FROM_IMPRESSION,
                    severity=SafetySeverity.WARNING,
                    field_id=fdef.field_id,
                    message=f"Abnormal finding in {fdef.label} ('{stems_in_finding[0]}') is not yet reflected in Impression.",
                )
            )

    # 2. Patient sex vs. anatomy sanity check
    all_report_text = " ".join(s.text for s in fields.values())
    if patient_context.patient_sex == "M":
        m_fem = FEMALE_ONLY_RE.search(all_report_text)
        if m_fem:
            issues.append(
                ParityIssue(
                    issue_id="parity_sex_male_female_organ",
                    code=ParityIssueCode.SEX_ANATOMY_MISMATCH,
                    severity=SafetySeverity.CRITICAL,
                    message=f"Patient sex is M, but report references female-specific anatomy ('{m_fem.group(0)}'). Verify patient demographics or text.",
                )
            )
    elif patient_context.patient_sex == "F":
        m_male = MALE_ONLY_RE.search(all_report_text)
        if m_male:
            issues.append(
                ParityIssue(
                    issue_id="parity_sex_female_male_organ",
                    code=ParityIssueCode.SEX_ANATOMY_MISMATCH,
                    severity=SafetySeverity.CRITICAL,
                    message=f"Patient sex is F, but report references male-specific anatomy ('{m_male.group(0)}'). Verify patient demographics or text.",
                )
            )

    # 3. Contrast / technique completeness
    if "contrast" in template.name.lower() and "contrast" not in template.technique_default.lower():
        issues.append(
            ParityIssue(
                issue_id="parity_contrast_incomplete",
                code=ParityIssueCode.CONTRAST_METADATA_INCOMPLETE,
                severity=SafetySeverity.WARNING,
                message="Contrast-enhanced protocol selected; ensure IV contrast administration details are documented in Technique.",
            )
        )

    return issues


def _extract_max_mm(state: FieldState) -> Optional[float]:
    mm_vals: list[float] = []
    for m in state.measurements:
        if m.unit == "mm":
            mm_vals.append(m.value)
        elif m.unit == "cm":
            mm_vals.append(m.value * 10.0)
    if not mm_vals:
        for match in re.finditer(r"(\d+(?:\.\d+)?)\s*(mm|cm)\b", state.text, re.IGNORECASE):
            val = float(match.group(1))
            mm_vals.append(val * 10.0 if match.group(2).lower() == "cm" else val)
    return max(mm_vals) if mm_vals else None


def evaluate_guidelines(
    *,
    template: ClinicalTemplateDef,
    fields: dict[str, FieldState],
    existing_guidelines: list[GuidelineRecommendation],
    cds_assist_enabled: bool,
) -> list[GuidelineRecommendation]:
    """Deterministic ACR / Fleischner Society 2017 incidental finding cards with explicit citations."""
    if not cds_assist_enabled:
        return []

    applied_ids = {g.guideline_id for g in existing_guidelines if g.applied}
    recs: list[GuidelineRecommendation] = []

    for fdef in template.fields:
        if fdef.field_id == "impression":
            continue
        st = fields.get(fdef.field_id)
        if not st or not st.is_abnormal:
            continue
        low = st.text.lower()
        size_mm = _extract_max_mm(st)

        # 1. Fleischner Society 2017 Pulmonary Nodule
        if "nodule" in low and fdef.field_id in ("lungs_airways", "lungs_pleura"):
            if size_mm is not None and size_mm >= 8.0:
                gid = f"fleischner_solid_ge8_{fdef.field_id}"
                recs.append(
                    GuidelineRecommendation(
                        guideline_id=gid,
                        guideline_name="Fleischner Society 2017",
                        citation_source="MacMahon et al., Radiology 2017 (Solid Nodule >= 8 mm)",
                        trigger_field_id=fdef.field_id,
                        trigger_finding=f"Solid pulmonary nodule ({size_mm:.1f} mm)",
                        recommendation_text=(
                            "Per Fleischner Society 2017 guidelines for a solid pulmonary nodule >= 8 mm, "
                            "consider follow-up CT at 3 months, PET/CT, or tissue sampling depending on clinical risk."
                        ),
                        applied=gid in applied_ids,
                    )
                )
            elif size_mm is not None and 6.0 <= size_mm < 8.0:
                gid = f"fleischner_solid_6to8_{fdef.field_id}"
                recs.append(
                    GuidelineRecommendation(
                        guideline_id=gid,
                        guideline_name="Fleischner Society 2017",
                        citation_source="MacMahon et al., Radiology 2017 (Solid Nodule 6-8 mm)",
                        trigger_field_id=fdef.field_id,
                        trigger_finding=f"Solid pulmonary nodule ({size_mm:.1f} mm)",
                        recommendation_text=(
                            "Per Fleischner Society 2017 guidelines for a 6-8 mm solid pulmonary nodule, "
                            "recommend follow-up chest CT in 6-12 months (and consider 18-24 months if high-risk)."
                        ),
                        applied=gid in applied_ids,
                    )
                )

        # 2. ACR Incidental Adrenal Nodule
        if "adrenal" in low and ("nodule" in low or "adenoma" in low or "lesion" in low):
            hu_m = re.search(r"(-?\d+(?:\.\d+)?)\s*hu\b", low)
            hu_val = float(hu_m.group(1)) if hu_m else None
            gid = f"acr_adrenal_{fdef.field_id}"
            if hu_val is not None and hu_val <= 10.0:
                rec_text = (
                    f"Per ACR Incidental Adrenal Findings Committee, adrenal nodule measuring {hu_val:g} HU (<= 10 HU) "
                    "is diagnostic of a benign lipid-rich adenoma; no further imaging follow-up is required."
                )
            else:
                rec_text = (
                    "Per ACR Incidental Adrenal Findings Committee, consider dedicated adrenal washout CT or chemical-shift MRI "
                    "for indeterminate adrenal nodule >= 1 cm if no prior stability is documented."
                )
            recs.append(
                GuidelineRecommendation(
                    guideline_id=gid,
                    guideline_name="ACR Incidental Adrenal",
                    citation_source="Mayo-Smith et al., JACR 2017",
                    trigger_field_id=fdef.field_id,
                    trigger_finding="Incidental adrenal nodule",
                    recommendation_text=rec_text,
                    applied=gid in applied_ids,
                )
            )

        # 3. ACR Incidental Renal Cyst
        if "renal" in low and "cyst" in low and "bosniak" not in low:
            gid = f"acr_renal_cyst_{fdef.field_id}"
            recs.append(
                GuidelineRecommendation(
                    guideline_id=gid,
                    guideline_name="ACR Incidental Renal Mass",
                    citation_source="Herts et al., JACR 2018",
                    trigger_field_id=fdef.field_id,
                    trigger_finding="Incidental renal cyst",
                    recommendation_text=(
                        "Per ACR Incidental Renal Mass guidelines, homogeneous low-attenuation renal cyst (-10 to 20 HU) "
                        "is benign (Bosniak I) and requires no further follow-up."
                    ),
                    applied=gid in applied_ids,
                )
            )

        # 4. ACR Incidental Hepatic Cyst
        if ("hepatic" in low or "liver" in low) and "cyst" in low:
            gid = f"acr_hepatic_cyst_{fdef.field_id}"
            recs.append(
                GuidelineRecommendation(
                    guideline_id=gid,
                    guideline_name="ACR Incidental Liver Lesion",
                    citation_source="Gore et al., JACR 2017",
                    trigger_field_id=fdef.field_id,
                    trigger_finding="Incidental hepatic cyst",
                    recommendation_text=(
                        "Per ACR Incidental Liver Lesion guidelines, sharp-margin homogeneous low-attenuation hepatic cyst "
                        "is benign and requires no further imaging follow-up."
                    ),
                    applied=gid in applied_ids,
                )
            )

    return recs
