"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Check, Copy, RefreshCw } from "lucide-react";
import { apiFetch } from "@/lib/api";

export default function InteropExportPage() {
  const [sessionId, setSessionId] = useState("demo_session_01");
  const [accessionNumber, setAccessionNumber] = useState("RAD-2026-10482");
  const [hl7Payload, setHl7Payload] = useState("");
  const [fhirPayload, setFhirPayload] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [copiedType, setCopiedType] = useState<"hl7" | "fhir" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadExports = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [hl7Data, fhirData] = await Promise.all([
        apiFetch<{ hl7: string }>("/api/v1/export/hl7", {
          method: "POST",
          body: JSON.stringify({ sessionId, accessionNumber }),
        }),
        apiFetch<{ fhir: Record<string, unknown> }>("/api/v1/export/fhir", {
          method: "POST",
          body: JSON.stringify({ sessionId }),
        }),
      ]);
      setHl7Payload(hl7Data.hl7 || "");
      setFhirPayload(JSON.stringify(fhirData.fhir || {}, null, 2));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate interoperability payloads");
    } finally {
      setIsLoading(false);
    }
  }, [sessionId, accessionNumber]);

  useEffect(() => {
    void loadExports();
  }, [loadExports]);

  const handleCopy = async (kind: "hl7" | "fhir", text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedType(kind);
    window.setTimeout(() => setCopiedType(null), 1600);
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
      <div className="flex flex-col justify-between gap-4 border-b border-slate-800 pb-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-bold text-white">RIS / PACS Interoperability Payloads</h1>
          <p className="mt-1 text-sm text-slate-400">
            Deterministic HL7v2 ORU^R01 (2.5.1) and FHIR R4 DiagnosticReport payloads generated from active Firestore session state.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            type="text"
            value={sessionId}
            onChange={(e) => setSessionId(e.target.value)}
            aria-label="Session ID"
            placeholder="Session ID"
            className="h-9 w-40 rounded-md border border-slate-700 bg-slate-900 px-3 font-mono text-xs text-slate-100"
          />
          <input
            type="text"
            value={accessionNumber}
            onChange={(e) => setAccessionNumber(e.target.value)}
            aria-label="Accession number"
            placeholder="Accession"
            className="h-9 w-40 rounded-md border border-slate-700 bg-slate-900 px-3 font-mono text-xs text-slate-100"
          />
          <button
            type="button"
            onClick={() => void loadExports()}
            disabled={isLoading}
            className="inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-700 bg-slate-900 px-3.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? "animate-spin" : ""}`} />
            <span>Regenerate</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-950/30 p-3 text-xs text-rose-200">{error}</div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">HL7v2 ORU^R01 Message</h2>
            <button
              type="button"
              onClick={() => void handleCopy("hl7", hl7Payload)}
              className="inline-flex items-center gap-1.5 rounded border border-slate-700 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
            >
              {copiedType === "hl7" ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              <span>{copiedType === "hl7" ? "Copied" : "Copy HL7"}</span>
            </button>
          </div>
          <pre className="max-h-[520px] overflow-x-auto rounded-md border border-slate-800 bg-slate-950 p-3.5 font-mono text-[11px] leading-relaxed text-slate-300">
            {hl7Payload}
          </pre>
        </section>

        <section className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">FHIR R4 DiagnosticReport</h2>
            <button
              type="button"
              onClick={() => void handleCopy("fhir", fhirPayload)}
              className="inline-flex items-center gap-1.5 rounded border border-slate-700 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
            >
              {copiedType === "fhir" ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              <span>{copiedType === "fhir" ? "Copied" : "Copy JSON"}</span>
            </button>
          </div>
          <pre className="max-h-[520px] overflow-x-auto rounded-md border border-slate-800 bg-slate-950 p-3.5 font-mono text-[11px] leading-relaxed text-slate-300">
            {fhirPayload}
          </pre>
        </section>
      </div>
    </div>
  );
}
