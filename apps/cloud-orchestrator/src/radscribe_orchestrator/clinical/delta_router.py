"""Kill-Switch-gated Vertex AI DeltaOp router, Impression synthesizer, Style extractor, and Template remapper.

Never uses consumer GEMINI_API_KEY. Every LLM call strictly requires:
1. RuntimeFlagsGuard.evaluate().allowed == True (ai_enabled && now < ai_enabled_until)
2. Vertex AI IAM in pinned regional location (us-central1 / us-east4)
3. CDS-adjacent synthesis additionally respects flags.cds_assist_enabled

When AI is OFF ($0.00 standby) or USE_MOCK_AI_ADAPTERS=true, deterministic keyword/regex
routing operates locally with zero outbound network calls.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from radscribe_schemas import (
    DeltaMeasurement,
    DeltaOp,
    DeltaOpAction,
    FewShotStyleExample,
    FieldState,
    Laterality,
    StyleProfile,
    UsageTelemetryEvent,
)

from ..config.ai_guard import RuntimeFlagsGuard
from ..store import StateStore
from .safety_and_guidelines import _detect_laterality, detect_critical_findings_deterministic
from .templates import ClinicalTemplateDef

_MEAS_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(mm|cm|HU|%)\b", re.IGNORECASE)
_NEGATED_RE = re.compile(r"^(?:no|without|negative\s+for|normal|unremarkable|clear)\b", re.IGNORECASE)
_IMPRESSION_SUMMARY_RE = re.compile(
    r"\b(no\s+acute\s+(?:abnormality|abnormalities|findings|disease|process)|"
    r"no\s+significant\s+interval\s+change|unremarkable\s+(?:exam|study|mri|ct|radiograph)|"
    r"stable\s+(?:exam|study|appearance|findings)|correlate\s+clinically|"
    r"recommend\s+(?:follow[\s-]?up|correlation|dedicated|ultrasound|mri|ct|biopsy)|"
    r"follow[\s-]?up\s+(?:mri|ct|ultrasound|imaging|recommended)|"
    r"benign\s+appearing|likely\s+benign|suspicious\s+for\s+malignancy)\b",
    re.IGNORECASE,
)
_CLINICAL_FINDING_RE = re.compile(
    r"\b(nodule|mass|lesion|cyst|effusion|calcific\w*|stenos\w*|dilat\w*|enhanc\w*|"
    r"hyperintens\w*|hypointens\w*|isointens\w*|t1|t2|dwi|adc|flair|opacity|opacit\w*|"
    r"hernia|fracture|edema|thromb\w*|aneurysm|adenopathy|lymphadenopathy|ascites|"
    r"thicken\w*|stranding|fluid|stone|calcul\w*|polyp|fibroid|steatosis|cirrhosis|"
    r"infarct\w*|hemorrhag\w*|hematoma|pneumothorax|embol\w*|neoplasm|metasta\w*|"
    r"malignan\w*|carcinoma|adenoma|hemangioma|angiomyolipoma|ipmn|bosniak|"
    r"li-?rads|pi-?rads|ti-?rads|bi-?rads|fleischner|abscess|phlegmon|diverticul\w*|"
    r"obstruction|perforation|pneumoperitoneum|ischa?emi\w*|atrophy|hypertrophy|"
    r"consolidat\w*|atelectasis|infiltrate|effacement|hydrocephalus|cardiomegaly|"
    r"atherosclero\w*|ectasia|tortuos\w*|spondyl\w*|degenerative|osteophyt\w*|"
    r"postsurgical|post-?operative|resection|cholecystectomy|splenectomy|nephrectomy|"
    r"appendectomy|hysterectomy|stent|catheter|drain|port|pacemaker|clip|coil|"
    r"anterior|posterior|superior|inferior|medial|lateral|proximal|distal|bilateral|"
    r"unilateral|ipsilateral|contralateral|parenchym\w*|cortical|medullary|subcapsular|"
    r"exophytic|endophytic|intraluminal|extraluminal|mural|serosal|mucosal)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class RouterResult:
    ops: list[DeltaOp]
    model_used: str
    latency_ms: float
    prompt_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0


def _extract_measurements(text: str) -> list[DeltaMeasurement]:
    out: list[DeltaMeasurement] = []
    for m in _MEAS_RE.finditer(text):
        val = float(m.group(1))
        raw_u = m.group(2)
        unit = "HU" if raw_u.upper() == "HU" else raw_u.lower()
        if unit in ("mm", "cm", "HU", "%"):
            out.append(DeltaMeasurement(value=val, unit=unit))  # type: ignore[arg-type]
    return out


def _deterministic_route_clause(clause: str, template: ClinicalTemplateDef) -> Optional[DeltaOp]:
    """Route a single spoken clinical clause into the highest-scoring template field."""
    low = clause.lower().strip()
    if not low:
        return None

    best_field = template.fields[0].field_id
    best_score = -1
    for fdef in template.fields:
        score = 0
        lbl = fdef.label.lower()
        if re.search(rf"\b{re.escape(lbl)}\b", low):
            score += 8
        for kw in fdef.keywords:
            if len(kw) <= 3:
                if re.search(rf"\b{re.escape(kw)}\b", low):
                    score += 3
            elif kw in low:
                score += 3 if len(kw) >= 6 else 2
        if score > best_score:
            best_score = score
            best_field = fdef.field_id

    if best_score <= 0:
        # Check if it's an overall clinical summary/impression phrase
        if _IMPRESSION_SUMMARY_RE.search(low) and any(f.field_id == "impression" for f in template.fields):
            best_field = "impression"
        elif _CLINICAL_FINDING_RE.search(low) or _MEAS_RE.search(low):
            # Generic clinical finding without a named organ — route to impression rather than a random organ
            best_field = next(
                (f.field_id for f in template.fields if f.field_id == "impression"),
                template.fields[0].field_id,
            )
        else:
            # Non-clinical / ambient / random speech (e.g. "The dog ran very fast") -> omit completely
            return None

    # Strip explicit section prefix if dictated (e.g. "Liver: ...", "Kidneys: ...")
    cleaned_val = clause.strip()
    for fdef in template.fields:
        prefix_re = re.compile(rf"^(?:{re.escape(fdef.label)}|impression|findings)\s*[:,-]\s*", re.IGNORECASE)
        if prefix_re.match(cleaned_val):
            cleaned_val = prefix_re.sub("", cleaned_val).strip()
            break
    if cleaned_val and cleaned_val[-1] not in ".!?":
        cleaned_val += "."

    crit_hits = detect_critical_findings_deterministic(cleaned_val)
    return DeltaOp(
        action=DeltaOpAction.REPLACE,
        field_id=best_field,
        value=cleaned_val,
        laterality=_detect_laterality(cleaned_val),
        measurements=_extract_measurements(cleaned_val),
        is_negated=bool(_NEGATED_RE.search(cleaned_val)),
        acr_critical_cue=crit_hits[0] if crit_hits else None,
    )


def _deterministic_route(text: str, template: ClinicalTemplateDef) -> list[DeltaOp]:
    """Zero-cost multi-clause anatomical router that cleanly overrides matching template sections."""
    stripped = text.strip()
    if not stripped:
        return []

    # Split multi-sentence dictation so findings for different organs populate their respective fields
    clauses = [c.strip() for c in re.split(r"(?<=[.!?])\s+|\n+", stripped) if c.strip()]
    grouped: dict[str, DeltaOp] = {}
    order: list[str] = []

    for clause in clauses:
        op = _deterministic_route_clause(clause, template)
        if op is None:
            continue
        if op.field_id in grouped:
            prev = grouped[op.field_id]
            grouped[op.field_id] = prev.model_copy(
                update={
                    "value": f"{prev.value.rstrip()} {op.value.strip()}".strip(),
                    "measurements": [*prev.measurements, *op.measurements],
                    "is_negated": prev.is_negated and op.is_negated,
                    "acr_critical_cue": prev.acr_critical_cue or op.acr_critical_cue,
                }
            )
        else:
            grouped[op.field_id] = op
            order.append(op.field_id)

    return [grouped[fid] for fid in order]


def _vertex_generate_json(
    *,
    project_id: str,
    region: str,
    primary_model: str,
    fallback_model: str,
    prompt: str,
) -> tuple[dict[str, Any], str, int, int, int]:
    """Call Vertex AI IAM via google-genai with automatic fallback on 429/503."""
    from google import genai  # type: ignore
    from google.genai import types  # type: ignore

    client = genai.Client(vertexai=True, project=project_id, location=region)
    last_err: Optional[Exception] = None
    for model_name in (primary_model, fallback_model):
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.1,
                ),
            )
            text = (resp.text or "{}").strip()
            parsed = json.loads(text)
            usage = getattr(resp, "usage_metadata", None)
            in_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
            out_tok = int(getattr(usage, "candidates_token_count", 0) or 0)
            cached_tok = int(getattr(usage, "cached_content_token_count", 0) or 0)
            return parsed, model_name, in_tok, out_tok, cached_tok
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Vertex AI routing failed across primary and fallback models: {last_err}")


def route_utterance_to_deltas(
    *,
    transcript: str,
    template: ClinicalTemplateDef,
    style_profile: StyleProfile,
    guard: RuntimeFlagsGuard,
    store: StateStore,
    project_id: str,
    region: str,
    primary_model: str,
    fallback_model: str,
    use_mock: bool,
    session_id: Optional[str] = None,
) -> RouterResult:
    """Route free-speech radiology dictation into structured DeltaOp[] patches."""
    t0 = time.perf_counter()
    decision = guard.evaluate()

    if not decision.allowed or use_mock:
        ops = _deterministic_route(transcript, template)
        mode_label = "deterministic_standby" if not decision.allowed else "mock_router"
        return RouterResult(
            ops=ops,
            model_used=mode_label,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )

    fields_spec = "\n".join(f"- {f.field_id} ({f.label}, side={f.anatomy_side.value})" for f in template.fields)
    rules_spec = "\n".join(f"- {r}" for r in style_profile.phrasing_rules)
    prompt = (
        "You are a radiology transcription router. Map the verbatim utterance into compact JSON DeltaOp patches "
        "using ONLY numbers and clinical facts spoken by the radiologist. Do NOT invent findings.\n"
        "CRITICAL: If the utterance is non-clinical ambient speech, side conversation, greetings, or unrelated remarks "
        "(e.g. 'The dog ran very fast', 'hold on a second', 'thank you', 'can you grab coffee'), omit it completely "
        'and return {"operations": []}. NEVER force non-clinical speech into a report field.\n'
        f"Template: {template.name}\nAllowed field_ids:\n{fields_spec}\n"
        f"Style preferences ({style_profile.unit_rule}):\n{rules_spec}\n"
        'Return JSON: {"operations": [{"action": "upsert|append|replace|clear", "field_id": "...", '
        '"value": "...", "laterality": "left|right|bilateral|midline|unspecified", '
        '"measurements": [{"value": 12.4, "unit": "mm|cm|HU|%"}], "is_negated": false, "acr_critical_cue": null}]}\n'
        f"Verbatim utterance: {transcript}"
    )

    try:
        parsed, model_used, in_tok, out_tok, cached_tok = _vertex_generate_json(
            project_id=project_id,
            region=region,
            primary_model=primary_model,
            fallback_model=fallback_model,
            prompt=prompt,
        )
        raw_ops = parsed.get("operations", [])
        ops = [DeltaOp.model_validate(item) for item in raw_ops if isinstance(item, dict)]
        if not ops:
            ops = _deterministic_route(transcript, template)

        est_cost = round((in_tok * 0.00000015) + (out_tok * 0.0000006), 6)
        store.record_usage(
            UsageTelemetryEvent(
                session_id=session_id,
                provider="vertex_gemini",
                model_name=model_used,
                input_tokens=in_tok,
                output_tokens=out_tok,
                estimated_cost_usd=est_cost,
                recorded_at=datetime.now(timezone.utc),
            )
        )
        return RouterResult(
            ops=ops,
            model_used=model_used,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            prompt_tokens=in_tok,
            output_tokens=out_tok,
            cached_tokens=cached_tok,
        )
    except Exception:
        # Resilient fallback to deterministic routing so dictation never stalls
        ops = _deterministic_route(transcript, template)
        return RouterResult(
            ops=ops,
            model_used="deterministic_fallback",
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )


def synthesize_impression_draft(
    *,
    template: ClinicalTemplateDef,
    fields: dict[str, FieldState],
    style_profile: StyleProfile,
    guard: RuntimeFlagsGuard,
    store: StateStore,
    project_id: str,
    region: str,
    primary_model: str,
    fallback_model: str,
    use_mock: bool,
    session_id: Optional[str] = None,
) -> tuple[str, str]:
    """Synthesize an editable Impression draft from abnormal Findings (human review gate required)."""
    decision = guard.evaluate()
    abnormal_lines = [
        f"{fdef.label}: {fields[fdef.field_id].text}"
        for fdef in template.fields
        if fdef.field_id != "impression"
        and fdef.field_id in fields
        and fields[fdef.field_id].is_abnormal
    ]

    if not abnormal_lines:
        return (
            next((f.default_normal for f in template.fields if f.field_id == "impression"), "No acute abnormality."),
            "deterministic_normal",
        )

    # Strict CDS gate: require cds_assist_enabled OR return structured human-reviewable summary when disabled
    if not decision.flags.cds_assist_enabled:
        numbered = "\n".join(f"{i}. {line.split(': ', 1)[-1]}" for i, line in enumerate(abnormal_lines, start=1))
        return numbered, "deterministic_findings_summary"

    if not decision.allowed or use_mock:
        numbered = "\n".join(f"{i}. {line.split(': ', 1)[-1]}" for i, line in enumerate(abnormal_lines, start=1))
        return numbered, "deterministic_draft_preview"

    prompt = (
        "Synthesize a concise, clinically accurate radiology Impression draft strictly from these abnormal Findings. "
        "Do NOT add findings not present below. Format as numbered lines.\n"
        'Return JSON: {"impression": "1. ...\\n2. ..."}\n'
        + "\n".join(abnormal_lines)
    )
    try:
        parsed, model_used, in_tok, out_tok, _ = _vertex_generate_json(
            project_id=project_id,
            region=region,
            primary_model=primary_model,
            fallback_model=fallback_model,
            prompt=prompt,
        )
        draft = str(parsed.get("impression") or "").strip()
        if not draft:
            draft = "\n".join(f"{i}. {line.split(': ', 1)[-1]}" for i, line in enumerate(abnormal_lines, start=1))
        store.record_usage(
            UsageTelemetryEvent(
                session_id=session_id,
                provider="vertex_gemini",
                model_name=model_used,
                input_tokens=in_tok,
                output_tokens=out_tok,
                estimated_cost_usd=round((in_tok * 0.00000015) + (out_tok * 0.0000006), 6),
                recorded_at=datetime.now(timezone.utc),
            )
        )
        return draft, model_used
    except Exception:
        numbered = "\n".join(f"{i}. {line.split(': ', 1)[-1]}" for i, line in enumerate(abnormal_lines, start=1))
        return numbered, "deterministic_fallback"


def extract_style_profile_from_scrubbed(
    *,
    radiologist_name: str,
    modality: str,
    scrubbed_reports: list[str],
    guard: RuntimeFlagsGuard,
    store: StateStore,
    project_id: str,
    region: str,
    primary_model: str,
    fallback_model: str,
    use_mock: bool,
) -> tuple[StyleProfile, float, str]:
    """Analyze de-identified prior reports to infer phrasing rules, unit style, and few-shot pairs."""
    t0 = time.perf_counter()
    joined = "\n---\n".join(scrubbed_reports)
    low = joined.lower()

    # Deterministic baseline inference (works even at $0.00 standby)
    mm_count = len(re.findall(r"\b\d+(?:\.\d+)?\s*mm\b", low))
    cm_count = len(re.findall(r"\b\d+(?:\.\d+)?\s*cm\b", low))
    if mm_count > 0 and cm_count == 0:
        unit_rule = "always_mm"
    elif cm_count > 0 and mm_count == 0:
        unit_rule = "always_cm"
    else:
        unit_rule = "mm_under_10_cm_over"

    impression_format = "numbered" if re.search(r"(?m)^\s*1[.)]\s+", joined) else ("bulleted" if re.search(r"(?m)^\s*[-•]\s+", joined) else "prose")
    header_case = "UPPER" if re.search(r"(?m)^(?:FINDINGS|IMPRESSION)\s*:", joined) else "Title"

    decision = guard.evaluate()
    if decision.allowed and not use_mock and scrubbed_reports:
        prompt = (
            "Extract the radiologist's reporting style preferences and 2-3 few-shot formatting pairs from these "
            "de-identified radiology reports.\n"
            'Return JSON: {"unit_rule": "mm_under_10_cm_over|always_mm|always_cm", '
            '"impression_format": "numbered|bulleted|prose", "section_header_case": "UPPER|Title", '
            '"phrasing_rules": ["..."], "few_shot_examples": [{"narrative": "...", "field_id": "lungs_airways", "formatted_value": "..."}]}\n'
            f"Reports:\n{joined[:12000]}"
        )
        try:
            parsed, model_used, in_tok, out_tok, _ = _vertex_generate_json(
                project_id=project_id,
                region=region,
                primary_model=primary_model,
                fallback_model=fallback_model,
                prompt=prompt,
            )
            store.record_usage(
                UsageTelemetryEvent(
                    provider="vertex_gemini",
                    model_name=model_used,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    estimated_cost_usd=round((in_tok * 0.00000015) + (out_tok * 0.0000006), 6),
                    recorded_at=datetime.now(timezone.utc),
                )
            )
            profile = StyleProfile(
                radiologist_name=radiologist_name or "Attending Radiologist",
                modality=modality if modality in ("ALL", "XR", "CT", "MRI", "CT_CAP") else "ALL",  # type: ignore[arg-type]
                unit_rule=parsed.get("unit_rule", unit_rule),
                impression_format=parsed.get("impression_format", impression_format),
                section_header_case=parsed.get("section_header_case", header_case),
                phrasing_rules=list(parsed.get("phrasing_rules") or [])[:6],
                few_shot_examples=[
                    FewShotStyleExample.model_validate(x)
                    for x in (parsed.get("few_shot_examples") or [])[:4]
                    if isinstance(x, dict)
                ],
                updated_at=datetime.now(timezone.utc),
            )
            return profile, round((time.perf_counter() - t0) * 1000.0, 2), model_used
        except Exception:
            pass

    profile = StyleProfile(
        radiologist_name=radiologist_name or "Attending Radiologist",
        modality=modality if modality in ("ALL", "XR", "CT", "MRI", "CT_CAP") else "ALL",  # type: ignore[arg-type]
        unit_rule=unit_rule,  # type: ignore[arg-type]
        impression_format=impression_format,  # type: ignore[arg-type]
        section_header_case=header_case,  # type: ignore[arg-type]
        phrasing_rules=[
            f"Detected measurement preference: {unit_rule} ({mm_count} mm tokens, {cm_count} cm tokens).",
            f"Impression structure: {impression_format} format with {header_case} section headers.",
            "Concise declarative anatomical prose preserving explicit Series/Image provenance.",
        ],
        few_shot_examples=[
            FewShotStyleExample(
                narrative="Right upper lobe nodule measures 18.4 mm",
                field_id="lungs_airways",
                formatted_value="18.4 mm solid pulmonary nodule in the right upper lobe."
                if unit_rule == "always_mm"
                else "1.8 cm solid pulmonary nodule in the right upper lobe.",
            )
        ],
        updated_at=datetime.now(timezone.utc),
    )
    return profile, round((time.perf_counter() - t0) * 1000.0, 2), "deterministic_style_profiler"


def remap_fields_to_template(
    *,
    source_fields: dict[str, FieldState],
    target_template: ClinicalTemplateDef,
) -> tuple[list[DeltaOp], float]:
    """Re-project abnormal dictated findings cleanly onto a new template mid-dictation."""
    t0 = time.perf_counter()
    ops: list[DeltaOp] = []
    target_ids = {f.field_id for f in target_template.fields}

    for fid, st in source_fields.items():
        if not st.is_abnormal or fid == "impression":
            continue
        if fid in target_ids:
            ops.append(
                DeltaOp(
                    action=DeltaOpAction.UPSERT,
                    field_id=fid,
                    value=st.text,
                    laterality=st.laterality,
                    measurements=list(st.measurements),
                    is_negated=False,
                )
            )
        else:
            routed = _deterministic_route(st.text, target_template)
            ops.extend(routed)

    return ops, round((time.perf_counter() - t0) * 1000.0, 2)
