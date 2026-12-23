"""Generate JSON Schema files and TypeScript/Zod contracts from canonical Pydantic v2 models."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

PKG_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PKG_ROOT / "python"))

from pydantic import BaseModel  # noqa: E402
from radscribe_schemas import (  # noqa: E402
    SCHEMA_VERSION,
    AuditLogEntry,
    CalibrationProfile,
    ClinicalVoiceMacro,
    CriticalCommunicationLog,
    DeltaOp,
    DemoCasePreset,
    DictationTranscriptEvent,
    EventEnvelope,
    ExamScheduleItem,
    FieldDiffItem,
    FieldState,
    GeminiPriorExtractionOutput,
    GuidelineRecommendation,
    LatencyMetrics,
    LongitudinalDelta,
    MarkingEvent,
    MeasurementTokenNode,
    ModalityConfig,
    MonitorInfo,
    PairingToken,
    ParityIssue,
    PatientContext,
    PriorComparisonEntry,
    PriorMarkingRecord,
    QAConfig,
    QAFlagEvent,
    ReportDiffRecord,
    ReportDocument,
    ReportTemplate,
    RuleProposal,
    RuntimeFlags,
    SafetyFlag,
    Session,
    SessionDictationState,
    StyleProfile,
    SuggestionRecord,
    TranscriptUtterance,
    USDiscrepancyFlag,
    USMeasurementBatchEvent,
    USMeasurementRow,
    UsageTelemetryEvent,
    UserProfile,
)

EXPORTED_MODELS: list[type[BaseModel]] = [
    EventEnvelope,
    MarkingEvent,
    PriorMarkingRecord,
    GeminiPriorExtractionOutput,
    LongitudinalDelta,
    RuntimeFlags,
    QAConfig,
    QAFlagEvent,
    ModalityConfig,
    CalibrationProfile,
    MonitorInfo,
    UserProfile,
    PairingToken,
    ReportTemplate,
    MeasurementTokenNode,
    ReportDocument,
    Session,
    SessionDictationState,
    DeltaOp,
    FieldState,
    TranscriptUtterance,
    PatientContext,
    PriorComparisonEntry,
    ExamScheduleItem,
    ClinicalVoiceMacro,
    StyleProfile,
    SafetyFlag,
    GuidelineRecommendation,
    ParityIssue,
    CriticalCommunicationLog,
    LatencyMetrics,
    USMeasurementRow,
    USDiscrepancyFlag,
    USMeasurementBatchEvent,
    FieldDiffItem,
    ReportDiffRecord,
    RuleProposal,
    SuggestionRecord,
    DictationTranscriptEvent,
    UsageTelemetryEvent,
    AuditLogEntry,
    DemoCasePreset,
]


def _resolve_ref(ref: str, defs: dict[str, Any]) -> dict[str, Any]:
    name = ref.split("/")[-1]
    return defs[name]


def _json_schema_to_zod(schema: dict[str, Any], defs: dict[str, Any]) -> str:
    if "$ref" in schema:
        return _json_schema_to_zod(_resolve_ref(schema["$ref"], defs), defs)

    if "const" in schema:
        return f"z.literal({json.dumps(schema['const'])})"

    if "enum" in schema:
        values = schema["enum"]
        if all(isinstance(v, str) for v in values):
            args = ", ".join(json.dumps(v) for v in values)
            return f"z.enum([{args}])"
        union_parts = ", ".join(f"z.literal({json.dumps(v)})" for v in values)
        return f"z.union([{union_parts}])"

    if "anyOf" in schema:
        variants = schema["anyOf"]
        nullable = any(v.get("type") == "null" for v in variants)
        non_null = [v for v in variants if v.get("type") != "null"]
        if len(non_null) == 1:
            base = _json_schema_to_zod(non_null[0], defs)
            return f"{base}.nullable()" if nullable else base
        parts = [_json_schema_to_zod(v, defs) for v in non_null]
        expr = f"z.union([{', '.join(parts)}])"
        return f"{expr}.nullable()" if nullable else expr

    schema_type = schema.get("type")
    if schema_type == "string":
        base = "z.string()"
        if "minLength" in schema:
            base += f".min({schema['minLength']})"
        if "maxLength" in schema:
            base += f".max({schema['maxLength']})"
        return base
    if schema_type == "integer":
        base = "z.number().int()"
        if "minimum" in schema:
            base += f".min({schema['minimum']})"
        if "maximum" in schema:
            base += f".max({schema['maximum']})"
        return base
    if schema_type == "number":
        base = "z.number()"
        if "minimum" in schema:
            base += f".min({schema['minimum']})"
        if "exclusiveMinimum" in schema:
            base += f".gt({schema['exclusiveMinimum']})"
        if "maximum" in schema:
            base += f".max({schema['maximum']})"
        return base
    if schema_type == "boolean":
        return "z.boolean()"
    if schema_type == "null":
        return "z.null()"
    if schema_type == "array":
        item_schema = _json_schema_to_zod(schema.get("items", {}), defs)
        base = f"z.array({item_schema})"
        if "minItems" in schema:
            base += f".min({schema['minItems']})"
        return base
    if schema_type == "object":
        props = schema.get("properties")
        if props is None:
            addl = schema.get("additionalProperties")
            if isinstance(addl, dict):
                return f"z.record(z.string(), {_json_schema_to_zod(addl, defs)})"
            return "z.record(z.string(), z.unknown())"
        required = set(schema.get("required", []))
        lines: list[str] = []
        for prop_name, prop_schema in props.items():
            zod_type = _json_schema_to_zod(prop_schema, defs)
            if prop_name not in required:
                zod_type += ".optional()"
            lines.append(f"  {json.dumps(prop_name)}: {zod_type},")
        strict_suffix = ".strict()" if schema.get("additionalProperties") is False else ""
        return "z.object({\n" + "\n".join(lines) + "\n})" + strict_suffix

    return "z.unknown()"


def main() -> None:
    json_out_dir = PKG_ROOT / "generated" / "json-schema"
    json_out_dir.mkdir(parents=True, exist_ok=True)
    ts_out_dir = PKG_ROOT / "ts" / "src"
    ts_out_dir.mkdir(parents=True, exist_ok=True)

    ts_blocks: list[str] = [
        "// AUTO-GENERATED from packages/event-schemas/python/radscribe_schemas/models.py",
        "// Do NOT edit manually. Re-run: python packages/event-schemas/scripts/generate_schemas.py",
        "",
        'import { z } from "zod";',
        "",
        f'export const SCHEMA_VERSION = "{SCHEMA_VERSION}" as const;',
        "",
    ]

    for model in EXPORTED_MODELS:
        schema = model.model_json_schema()
        schema_file = json_out_dir / f"{model.__name__}.schema.json"
        schema_file.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")

        defs = schema.get("$defs", {})
        zod_expr = _json_schema_to_zod(schema, defs)
        ts_blocks.append(f"export const {model.__name__}Schema = {zod_expr};")
        ts_blocks.append(f"export type {model.__name__} = z.infer<typeof {model.__name__}Schema>;")
        ts_blocks.append("")

    (ts_out_dir / "generated.ts").write_text("\n".join(ts_blocks), encoding="utf-8")
    (ts_out_dir / "index.ts").write_text('export * from "./generated";\n', encoding="utf-8")
    print(f"Generated {len(EXPORTED_MODELS)} JSON schemas and ts/src/generated.ts")


if __name__ == "__main__":
    main()
