"""Gated Vertex AI (gemini-2.5-flash) fallback extractor for flattened prior key images.

STRICT NON-SaMD RULES:
1. Only invoked when RuntimeFlagsGuard.evaluate().allowed is True.
2. Only reads EXISTING human-drawn calipers, arrows, labels, and HUD text burned into
   flattened PNG/JPG secondary captures (DICOM SR/GSPS always takes deterministic priority).
3. Prompt and strict Pydantic schema (extra='forbid') explicitly forbid pathology detection,
   malignancy scoring, or unannotated pixel interpretation.
4. All AI-extracted PriorMarkingRecords are persisted with verified=False and CANNOT be
   linked into an active clinical report until human sign-off in the Extraction Inspector.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, Protocol

from radscribe_schemas import (
    ExtractionMethod,
    GeminiPriorExtractionItem,
    GeminiPriorExtractionOutput,
    PrimitiveType,
    PriorEventType,
    PriorMarkingRecord,
    UsageTelemetryEvent,
)

from ..config.ai_guard import RuntimeFlagsGuard
from ..math.longitudinal import parse_measurement_text
from ..store import StateStore

NON_SAMD_EXTRACTION_PROMPT = """
You are a strictly administrative OCR & annotation transcriber (Non-SaMD).
ONLY transcribe markings, calipers, measurement labels, arrows, and corner HUD metadata
(Series, Image, Study Date) ALREADY DRAWN by a human radiologist on this de-identified key image.

PROHIBITED (DO NOT DO):
- Do NOT interpret unannotated anatomy or medical image pixels.
- Do NOT diagnose disease, estimate malignancy risk, or write clinical impressions.
- Do NOT invent measurements or add fields outside the strict JSON schema.
""".strip()


class GeminiClientAdapter(Protocol):
    def extract_markings(
        self,
        image_bytes: bytes,
        mime_type: str,
        model_name: str,
    ) -> tuple[GeminiPriorExtractionOutput, int, int]:
        """Return (validated_output, input_tokens, output_tokens)."""
        ...


class MockGeminiAdapter:
    """Deterministic local/CI adapter simulating Vertex AI Structured Outputs without network."""

    def __init__(self) -> None:
        self.call_count = 0

    def extract_markings(
        self,
        image_bytes: bytes,
        mime_type: str,
        model_name: str,
    ) -> tuple[GeminiPriorExtractionOutput, int, int]:
        self.call_count += 1
        output = GeminiPriorExtractionOutput(
            hud_series_number=4,
            hud_image_number=108,
            hud_study_date="2025-06-14",
            extracted_markings=[
                GeminiPriorExtractionItem(
                    series_number=4,
                    image_number=108,
                    study_date="2025-06-14",
                    primitive_type=PrimitiveType.LINEAR_CALIPER,
                    raw_measurement_text="14.2 mm",
                    user_label="Burned-in prior caliper (unverified)",
                    confidence=0.94,
                )
            ],
        )
        return output, 820, 145


class VertexGeminiAdapter:
    """Live Google Vertex AI gemini-2.5-flash Structured Output client."""

    def __init__(self, project_id: str, location: str) -> None:
        self._project_id = project_id
        self._location = location

    def extract_markings(
        self,
        image_bytes: bytes,
        mime_type: str,
        model_name: str,
    ) -> tuple[GeminiPriorExtractionOutput, int, int]:
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore

        client = genai.Client(vertexai=True, project=self._project_id, location=self._location)
        response = client.models.generate_content(
            model=model_name,
            contents=[
                NON_SAMD_EXTRACTION_PROMPT,
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            ],
            config=types.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
                response_schema=GeminiPriorExtractionOutput,
            ),
        )
        parsed = GeminiPriorExtractionOutput.model_validate_json(response.text)
        usage = getattr(response, "usage_metadata", None)
        in_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
        out_tok = int(getattr(usage, "candidates_token_count", 0) or 0)
        return parsed, in_tok, out_tok


@dataclass
class PriorExtractionResult:
    mode: str
    reason: str
    records: list[PriorMarkingRecord]


def extract_flattened_prior_image(
    *,
    image_b64: str,
    mime_type: str,
    study_id: str,
    fallback_study_date: str,
    modality: str,
    guard: RuntimeFlagsGuard,
    store: StateStore,
    adapter: GeminiClientAdapter,
    model_name: str = "gemini-2.5-flash",
    session_id: Optional[str] = None,
) -> PriorExtractionResult:
    """Gate flattened prior extraction behind fail-closed RuntimeFlagsGuard."""
    decision = guard.evaluate()
    if not decision.allowed:
        return PriorExtractionResult(
            mode="deterministic_standby_zero_cost",
            reason=decision.reason,
            records=[],
        )

    image_bytes = base64.b64decode(image_b64)
    output, in_tok, out_tok = adapter.extract_markings(
        image_bytes=image_bytes,
        mime_type=mime_type,
        model_name=model_name,
    )

    # Approximate gemini-2.5-flash spend telemetry ($0.15 / 1M in, $0.60 / 1M out)
    est_cost = round((in_tok * 0.15 + out_tok * 0.60) / 1_000_000.0, 6)
    store.record_usage(
        UsageTelemetryEvent(
            session_id=session_id,
            provider="vertex_gemini",
            model_name=model_name,
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=est_cost,
            recorded_at=datetime.now(timezone.utc),
        )
    )

    records: list[PriorMarkingRecord] = []
    for item in output.extracted_markings:
        meas = parse_measurement_text(item.raw_measurement_text, confidence=item.confidence)
        rec = PriorMarkingRecord(
            event_type=PriorEventType.INDEXED,
            study_id=study_id,
            study_date=item.study_date or output.hud_study_date or fallback_study_date,
            modality=modality,
            series_number=item.series_number or output.hud_series_number,
            image_number=item.image_number or output.hud_image_number,
            primitive_type=item.primitive_type,
            measurement=meas,
            user_label=item.user_label,
            extraction_method=ExtractionMethod.GEMINI_OCR,
            verified=False,  # Mandatory human verification gate
            verified_by=None,
            verified_at=None,
        )
        store.upsert_prior_marking(rec)
        records.append(rec)

    return PriorExtractionResult(mode="vertex_gemini_structured", reason=decision.reason, records=records)
