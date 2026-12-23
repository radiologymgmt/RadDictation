"""Deterministic RIS plain-text renderer, HL7v2 ORU^R01, FHIR R4 DiagnosticReport, and in-memory DLP text scrubber."""

from __future__ import annotations

import base64
import re
from datetime import datetime, timezone
from typing import Any, Optional

from radscribe_schemas import (
    CriticalCommunicationLog,
    FieldState,
    PatientContext,
    PriorComparisonEntry,
    StyleProfile,
)

from .templates import ClinicalTemplateDef

_PHI_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("PERSON_NAME", re.compile(r"\b(?:Patient|Name|Dr\.?)\s*[:]\s*[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2}\b")),
    ("MEDICAL_RECORD_NUMBER", re.compile(r"\b(?:MRN|Medical\s+Record\s+#?)\s*[:#]?\s*[A-Z0-9-]{4,16}\b", re.IGNORECASE)),
    ("ACCESSION_NUMBER", re.compile(r"\b(?:Accession|ACC)\s*[:#]?\s*[A-Z0-9-]{4,20}\b", re.IGNORECASE)),
    ("DATE_OF_BIRTH", re.compile(r"\b(?:DOB|Date\s+of\s+Birth)\s*[:]\s*\d{1,4}[-/]\d{1,2}[-/]\d{1,4}\b", re.IGNORECASE)),
    ("US_SOCIAL_SECURITY_NUMBER", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("PHONE_NUMBER", re.compile(r"\b(?:\+1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b")),
    ("EMAIL_ADDRESS", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
]


def _format_header(title: str, style: StyleProfile) -> str:
    return title.upper() if style.section_header_case == "UPPER" else title.title()


def render_plain_text_report(
    *,
    template: ClinicalTemplateDef,
    fields: dict[str, FieldState],
    style_profile: StyleProfile,
    patient_context: PatientContext,
    critical_comms: list[CriticalCommunicationLog],
    prior_comparisons: Optional[list[PriorComparisonEntry]] = None,
) -> tuple[str, list[dict[str, Any]]]:
    """Pure deterministic plain-text RIS/PACS report output (zero LLM prose)."""
    lines: list[dict[str, Any]] = []

    def add_line(line_id: str, text: str, *, is_header: bool = False, is_abnormal: bool = False, source_ids: Optional[list[str]] = None) -> None:
        lines.append(
            {
                "line_id": line_id,
                "text": text,
                "is_header": is_header,
                "is_abnormal": is_abnormal,
                "source_utterance_ids": source_ids or [],
            }
        )

    add_line("hdr_exam", f"{_format_header('EXAM', style_profile)}: {template.name}", is_header=True)
    add_line(
        "hdr_meta",
        f"ACCESSION: {patient_context.accession_number} | PATIENT: {patient_context.patient_sex}, {patient_context.patient_age}y",
    )
    indication = (patient_context.indication_override or "").strip() or template.indication_default
    add_line("hdr_indication", f"{_format_header('CLINICAL INDICATION', style_profile)}: {indication}")
    add_line("hdr_technique", f"{_format_header('TECHNIQUE', style_profile)}: {template.technique_default}")

    active_comparisons = [c for c in (prior_comparisons or []) if c.included]
    if active_comparisons:
        cmp_body = "; ".join(f"{c.exam_name} dated {c.date_of_service}" for c in active_comparisons)
        add_line("hdr_comparison", f"{_format_header('COMPARISON', style_profile)}: {cmp_body}.")
    elif patient_context.comparison_enabled and patient_context.prior_study:
        add_line(
            "hdr_comparison",
            f"{_format_header('COMPARISON', style_profile)}: {patient_context.prior_study.modality} dated {patient_context.prior_study.study_date}.",
        )
    else:
        add_line("hdr_comparison", f"{_format_header('COMPARISON', style_profile)}: None.")

    add_line("hdr_findings", f"\n{_format_header('FINDINGS', style_profile)}:", is_header=True)
    pelvis_started = False
    abdomen_started = False
    for fdef in template.fields:
        if fdef.field_id == "impression":
            continue
        if template.template_id == "mri_abdomen_pelvis":
            if not abdomen_started and fdef.field_id == "liver":
                abdomen_started = True
                add_line("hdr_abdomen", f"\n{_format_header('ABDOMEN', style_profile)}:", is_header=True)
            if not pelvis_started and fdef.field_id == "reproductive":
                pelvis_started = True
                add_line("hdr_pelvis", f"\n{_format_header('PELVIS', style_profile)}:", is_header=True)
        st = fields.get(fdef.field_id)
        txt = st.text if st else fdef.default_normal
        add_line(
            f"fld_{fdef.field_id}",
            f"{fdef.label}: {txt}",
            is_abnormal=bool(st and st.is_abnormal),
            source_ids=list(st.source_utterance_ids) if st else [],
        )

    add_line("hdr_impression", f"\n{_format_header('IMPRESSION', style_profile)}:", is_header=True)
    imp = fields.get("impression")
    imp_text = imp.text if imp else "No acute abnormality."
    imp_parts = [p.strip() for p in re.split(r"\n+", imp_text) if p.strip()]
    for idx, part in enumerate(imp_parts, start=1):
        clean_part = re.sub(r"^(?:\d+[.)]\s*|[-•]\s*)", "", part)
        if style_profile.impression_format == "numbered":
            formatted = f"{idx}. {clean_part}"
        elif style_profile.impression_format == "bulleted":
            formatted = f"- {clean_part}"
        else:
            formatted = clean_part
        add_line(
            f"imp_{idx}",
            formatted,
            is_abnormal=bool(imp and imp.is_abnormal),
            source_ids=list(imp.source_utterance_ids) if imp else [],
        )

    if critical_comms:
        add_line("hdr_crit", f"\n{_format_header('CRITICAL RESULT COMMUNICATION', style_profile)}:", is_header=True)
        for idx, c in enumerate(critical_comms, start=1):
            add_line(
                f"crit_{idx}",
                f"Critical finding ({c.finding_summary}) communicated to {c.communicated_to} via {c.method.value} at {c.timestamp_iso}.",
                is_abnormal=True,
            )

    plain_text = "\n".join(item["text"] for item in lines)
    return plain_text, lines


def serialize_hl7_oru_r01(
    *,
    template: ClinicalTemplateDef,
    fields: dict[str, FieldState],
    style_profile: StyleProfile,
    patient_context: PatientContext,
    critical_comms: list[CriticalCommunicationLog],
    accession_override: Optional[str] = None,
    prior_comparisons: Optional[list[PriorComparisonEntry]] = None,
) -> str:
    """Deterministic HL7v2 ORU^R01 (2.5.1) message serializer."""
    now = datetime.now(timezone.utc)
    ts = now.strftime("%Y%m%d%H%M%S")
    acc = (accession_override or patient_context.accession_number or "RAD-2026-00001").strip()
    plain_text, _ = render_plain_text_report(
        template=template,
        fields=fields,
        style_profile=style_profile,
        patient_context=patient_context,
        critical_comms=critical_comms,
        prior_comparisons=prior_comparisons,
    )

    segments = [
        f"MSH|^~\\&|RADSCRIBE|RADMGMT|RIS_PACS|RADMGMT|{ts}||ORU^R01^ORU_R01|MSG{ts}|P|2.5.1",
        f"PID|1||MRN-DEID^^^RADMGMT^MR||DEIDENTIFIED^PATIENT|||{patient_context.patient_sex}",
        f"OBR|1||{acc}|{template.loinc_code}^{template.name}^LN|||{ts}|||||||||||||||||F",
    ]
    for idx, line in enumerate(plain_text.splitlines(), start=1):
        escaped = line.replace("|", "\\F\\").replace("^", "\\S\\")
        segments.append(f"OBX|{idx}|TX|{template.loinc_code}^{template.name}^LN||{escaped}||||||F")
    return "\r\n".join(segments)


def serialize_fhir_diagnostic_report(
    *,
    template: ClinicalTemplateDef,
    fields: dict[str, FieldState],
    style_profile: StyleProfile,
    patient_context: PatientContext,
    critical_comms: list[CriticalCommunicationLog],
    prior_comparisons: Optional[list[PriorComparisonEntry]] = None,
) -> dict[str, Any]:
    """Deterministic FHIR R4 DiagnosticReport serializer."""
    now_iso = datetime.now(timezone.utc).isoformat()
    plain_text, _ = render_plain_text_report(
        template=template,
        fields=fields,
        style_profile=style_profile,
        patient_context=patient_context,
        critical_comms=critical_comms,
        prior_comparisons=prior_comparisons,
    )
    imp = fields.get("impression")
    conclusion = imp.text if imp else "No acute abnormality."
    if critical_comms:
        comm_lines = " ".join(
            f"Communicated {c.finding_summary} to {c.communicated_to} via {c.method.value} ({c.timestamp_iso})."
            for c in critical_comms
        )
        conclusion = f"{conclusion}\n{comm_lines}"

    return {
        "resourceType": "DiagnosticReport",
        "id": f"dr-{patient_context.accession_number.lower()}",
        "status": "preliminary",
        "category": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/v2-0074",
                        "code": "RAD",
                        "display": "Radiology",
                    }
                ]
            }
        ],
        "code": {
            "coding": [
                {
                    "system": "http://loinc.org",
                    "code": template.loinc_code,
                    "display": template.name,
                }
            ],
            "text": template.name,
        },
        "effectiveDateTime": now_iso,
        "issued": now_iso,
        "identifier": [
            {
                "system": "urn:radmgmt:accession",
                "value": patient_context.accession_number,
            }
        ],
        "conclusion": conclusion,
        "presentedForm": [
            {
                "contentType": "text/plain",
                "data": base64.b64encode(plain_text.encode("utf-8")).decode("ascii"),
            }
        ],
    }


def deidentify_prior_reports_in_memory(
    *,
    raw_text: str,
    gcp_project_id: str = "",
    gcp_region: str = "us-central1",
    use_cloud_dlp: bool = False,
) -> dict[str, Any]:
    """Stateless in-memory PHI redaction using regional Cloud DLP (when enabled) + deterministic regex pass."""
    docs = [chunk.strip() for chunk in re.split(r"\n-{3,}\n", raw_text) if chunk.strip()]
    if not docs:
        docs = [raw_text.strip()] if raw_text.strip() else []

    counts: dict[str, int] = {}
    previews: list[dict[str, Any]] = []
    dlp_provider = "regex_in_memory"

    dlp_client = None
    if use_cloud_dlp and gcp_project_id:
        try:
            from google.api_core.client_options import ClientOptions  # type: ignore
            from google.cloud import dlp_v2  # type: ignore

            dlp_endpoint = f"dlp.{gcp_region}.rep.googleapis.com"
            dlp_client = dlp_v2.DlpServiceClient(client_options=ClientOptions(api_endpoint=dlp_endpoint))
            dlp_provider = f"cloud_dlp_{gcp_region}"
        except Exception:
            dlp_client = None

    for idx, doc in enumerate(docs):
        scrubbed = doc
        if dlp_client is not None:
            try:
                parent = f"projects/{gcp_project_id}/locations/{gcp_region}"
                info_types = [
                    {"name": "PERSON_NAME"},
                    {"name": "PHONE_NUMBER"},
                    {"name": "EMAIL_ADDRESS"},
                    {"name": "DATE_OF_BIRTH"},
                    {"name": "MEDICAL_RECORD_NUMBER"},
                    {"name": "US_SOCIAL_SECURITY_NUMBER"},
                ]
                resp = dlp_client.deidentify_content(
                    request={
                        "parent": parent,
                        "deidentify_config": {
                            "info_type_transformations": {
                                "transformations": [
                                    {
                                        "info_types": info_types,
                                        "primitive_transformation": {"replace_with_info_type_config": {}},
                                    }
                                ]
                            }
                        },
                        "item": {"value": scrubbed},
                    }
                )
                scrubbed = resp.item.value
            except Exception:
                dlp_provider = "regex_in_memory_fallback"

        # Deterministic regex pass catches clinical labels & guarantees scrubbing in offline/test mode
        for info_type, pattern in _PHI_PATTERNS:
            matches = pattern.findall(scrubbed)
            if matches:
                counts[info_type] = counts.get(info_type, 0) + len(matches)
                scrubbed = pattern.sub(f"[{info_type}]", scrubbed)

        previews.append({"doc_index": idx, "scrubbed_text": scrubbed})

    return {
        "provider": dlp_provider,
        "original_count": len(docs),
        "redacted_entities": [{"info_type": k, "count": v} for k, v in sorted(counts.items())],
        "previews": previews,
    }
