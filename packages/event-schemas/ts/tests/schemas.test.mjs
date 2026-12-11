import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const pkgRoot = path.resolve(__dirname, "../..");
const jsonSchemaDir = path.join(pkgRoot, "generated", "json-schema");
const generatedTsPath = path.join(pkgRoot, "ts", "src", "generated.ts");

test("JSON schemas and generated TypeScript/Zod exports exist and stay in sync", () => {
  assert.ok(fs.existsSync(generatedTsPath), "ts/src/generated.ts must exist");
  const tsSource = fs.readFileSync(generatedTsPath, "utf-8");
  const requiredSchemas = [
    "EventEnvelope",
    "MarkingEvent",
    "PriorMarkingRecord",
    "GeminiPriorExtractionOutput",
    "LongitudinalDelta",
    "RuntimeFlags",
    "QAFlagEvent",
    "ModalityConfig",
    "CalibrationProfile",
    "ReportTemplate",
    "ReportDocument",
    "AuditLogEntry",
  ];
  for (const name of requiredSchemas) {
    const schemaPath = path.join(jsonSchemaDir, `${name}.schema.json`);
    assert.ok(fs.existsSync(schemaPath), `Missing JSON schema: ${name}.schema.json`);
    const parsed = JSON.parse(fs.readFileSync(schemaPath, "utf-8"));
    assert.equal(parsed.additionalProperties, false, `${name} must enforce extra=forbid`);
    assert.ok(tsSource.includes(`export const ${name}Schema =`), `Missing Zod export for ${name}`);
    assert.ok(tsSource.includes(`export type ${name} =`), `Missing TS type export for ${name}`);
  }
});
