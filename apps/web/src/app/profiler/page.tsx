"use client";

import React, { useState, type ChangeEvent } from "react";
import Link from "next/link";
import { Check, FileText, ShieldCheck, Sparkles, Upload } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { DEFAULT_STYLE_PROFILE, SAMPLE_PRIOR_REPORTS } from "@/lib/clinical/templates";
import type { DeIdRedactionResult, StyleProfile } from "@/lib/clinical/types";

export default function StyleProfilerPage() {
  const [rawText, setRawText] = useState<string>(SAMPLE_PRIOR_REPORTS);
  const [radiologistName, setRadiologistName] = useState<string>(DEFAULT_STYLE_PROFILE.radiologist_name);
  const [modality, setModality] = useState<StyleProfile["modality"]>("ALL");

  const [deidResult, setDeidResult] = useState<DeIdRedactionResult | null>(null);
  const [extractedProfile, setExtractedProfile] = useState<StyleProfile | null>(null);
  const [extractLatencyMs, setExtractLatencyMs] = useState<number>(0);
  const [modelUsed, setModelUsed] = useState<string>("");

  const [isDeidentifying, setIsDeidentifying] = useState(false);
  const [isExtracting, setIsExtracting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activated, setActivated] = useState(false);

  const handleFileUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    const chunks: string[] = [];
    for (const file of Array.from(files)) {
      chunks.push(await file.text());
    }
    setRawText(chunks.join("\n---\n"));
    setDeidResult(null);
    setExtractedProfile(null);
    setActivated(false);
  };

  const runDeidentification = async () => {
    setError(null);
    setIsDeidentifying(true);
    setDeidResult(null);
    setExtractedProfile(null);
    setActivated(false);
    try {
      const data = await apiFetch<DeIdRedactionResult>("/api/v1/profiler/deidentify", {
        method: "POST",
        body: JSON.stringify({ rawText }),
      });
      setDeidResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "De-identification failed");
    } finally {
      setIsDeidentifying(false);
    }
  };

  const runStyleExtraction = async () => {
    if (!deidResult) return;
    setError(null);
    setIsExtracting(true);
    setActivated(false);
    try {
      const data = await apiFetch<{ profile: StyleProfile; latencyMs: number; modelUsed: string }>(
        "/api/v1/profiler/extract",
        {
          method: "POST",
          body: JSON.stringify({
            radiologistName,
            modality,
            scrubbedReports: deidResult.previews.map((p) => p.scrubbed_text),
          }),
        }
      );
      setExtractedProfile(data.profile);
      setExtractLatencyMs(Number(data.latencyMs || 0));
      setModelUsed(data.modelUsed || "vertex_ai");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Style extraction failed");
    } finally {
      setIsExtracting(false);
    }
  };

  const handleActivate = () => {
    if (!extractedProfile) return;
    try {
      window.localStorage.setItem("radscribe_active_style_profile", JSON.stringify(extractedProfile));
    } catch {
      // ignore storage quota errors
    }
    setActivated(true);
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
      <div className="flex flex-col justify-between gap-4 border-b border-slate-800 pb-4 md:flex-row md:items-end">
        <div>
          <h1 className="text-xl font-bold text-white">Offline Style &amp; Field Profiler</h1>
          <p className="mt-1 text-sm text-slate-400">
            Scrubs PHI in-memory (regional Cloud DLP + deterministic regex) before extracting phrasing rules, unit preferences, and few-shot pairs.
          </p>
        </div>
        <Link
          href="/session/demo_session_01"
          className="inline-flex items-center gap-1.5 rounded-md border border-sky-500/40 bg-sky-500/10 px-3 py-1.5 text-xs font-semibold text-sky-300 hover:bg-sky-500/20"
        >
          Open Dictation Studio →
        </Link>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-950/30 p-3 text-xs text-rose-200">{error}</div>
      )}

      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
        <section className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-sm font-semibold text-white">01. Prior Report Upload &amp; DLP De-Identification</h2>
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800">
              <Upload className="h-3.5 w-3.5" />
              <span>Upload .txt / .json / .csv</span>
              <input type="file" accept=".txt,.json,.csv" multiple onChange={handleFileUpload} className="sr-only" />
            </label>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-400">Radiologist Name</label>
              <input
                type="text"
                value={radiologistName}
                onChange={(e) => setRadiologistName(e.target.value)}
                className="h-9 w-full rounded-md border border-slate-700 bg-slate-950 px-3 text-xs text-slate-100"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-400">Target Modality</label>
              <select
                value={modality}
                onChange={(e) => setModality(e.target.value as StyleProfile["modality"])}
                className="h-9 w-full rounded-md border border-slate-700 bg-slate-950 px-3 text-xs text-slate-100"
              >
                <option value="ALL">All Modalities</option>
                <option value="CT_CAP">CT CAP</option>
                <option value="CT">CT</option>
                <option value="MRI">MRI</option>
                <option value="XR">Chest / Radiography (XR)</option>
              </select>
            </div>
          </div>

          <div>
            <div className="mb-1 flex items-center justify-between">
              <label className="text-xs font-medium text-slate-400">Raw Prior Reports (Processed In-Memory Only)</label>
              <button
                type="button"
                onClick={() => {
                  setRawText(SAMPLE_PRIOR_REPORTS);
                  setDeidResult(null);
                  setExtractedProfile(null);
                }}
                className="text-xs text-sky-400 hover:underline"
              >
                Load Sample Batch
              </button>
            </div>
            <textarea
              value={rawText}
              onChange={(e) => {
                setRawText(e.target.value);
                setDeidResult(null);
              }}
              rows={10}
              className="w-full rounded-md border border-slate-700 bg-slate-950 p-3 font-mono text-xs leading-relaxed text-slate-200"
            />
          </div>

          <button
            type="button"
            disabled={isDeidentifying}
            onClick={runDeidentification}
            className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-md bg-slate-100 text-xs font-semibold text-slate-900 hover:opacity-90 disabled:opacity-50"
          >
            <ShieldCheck className="h-4 w-4" />
            <span>{isDeidentifying ? "Scrubbing PHI..." : "Run DLP De-Identification Preview"}</span>
          </button>
        </section>

        <section className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <h2 className="text-sm font-semibold text-white">02. De-Identified Diff &amp; Style Rule Extraction</h2>

          {!deidResult ? (
            <div className="rounded-md border border-dashed border-slate-700 p-8 text-center text-xs text-slate-400">
              <FileText className="mx-auto mb-2 h-6 w-6 opacity-60" />
              Run DLP de-identification first to verify zero PHI remains before extracting phrasing and unit rules.
            </div>
          ) : (
            <>
              <div className="rounded-md border border-emerald-500/35 bg-emerald-950/25 p-3 text-xs text-emerald-200">
                <div className="font-semibold">
                  Redacted {deidResult.original_count} document(s) in memory ({deidResult.provider})
                </div>
                <div className="mt-1 font-mono text-[11px] opacity-90">
                  {deidResult.redacted_entities.length > 0
                    ? deidResult.redacted_entities.map((e) => `${e.info_type}: ${e.count}`).join(" · ")
                    : "No residual PHI tokens detected"}
                </div>
              </div>

              <div className="max-h-48 space-y-2 overflow-y-auto">
                {deidResult.previews.map((prev) => (
                  <pre
                    key={prev.doc_index}
                    className="whitespace-pre-wrap rounded border border-slate-800 bg-slate-950 p-3 font-mono text-[11px] text-slate-300"
                  >
                    {prev.scrubbed_text}
                  </pre>
                ))}
              </div>

              <button
                type="button"
                disabled={isExtracting}
                onClick={runStyleExtraction}
                className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-md bg-sky-600 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
              >
                <Sparkles className="h-4 w-4" />
                <span>{isExtracting ? "Extracting Style Profile..." : "Extract Style Rules & Few-Shot Pairs"}</span>
              </button>
            </>
          )}

          {extractedProfile && (
            <div className="space-y-3 border-t border-slate-800 pt-3">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-white">Extracted Style Profile ({modelUsed})</span>
                <span className="font-mono text-slate-400 tabular-nums">{extractLatencyMs} ms</span>
              </div>

              <div className="space-y-1 text-xs text-slate-300">
                <div>
                  Units: <span className="font-mono text-sky-300">{extractedProfile.unit_rule}</span> · Impression:{" "}
                  <span className="font-mono text-sky-300">{extractedProfile.impression_format}</span> · Headers:{" "}
                  <span className="font-mono text-sky-300">{extractedProfile.section_header_case}</span>
                </div>
                <ul className="list-disc space-y-1 pl-4 pt-1 text-slate-400">
                  {extractedProfile.phrasing_rules.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              </div>

              <div className="space-y-1.5">
                <div className="text-xs font-medium text-slate-300">
                  Extracted Few-Shot Pairs ({extractedProfile.few_shot_examples.length})
                </div>
                {extractedProfile.few_shot_examples.map((ex, idx) => (
                  <div key={idx} className="rounded border border-slate-800 bg-slate-950 p-2.5 text-[11px]">
                    <div className="text-slate-400">&quot;{ex.narrative}&quot;</div>
                    <div className="mt-1 font-mono text-sky-400">
                      [{ex.field_id}] → &quot;{ex.formatted_value}&quot;
                    </div>
                  </div>
                ))}
              </div>

              <button
                type="button"
                onClick={handleActivate}
                className="inline-flex h-9 w-full items-center justify-center gap-2 rounded-md border border-sky-500/40 bg-sky-600/15 text-xs font-semibold text-sky-300 hover:bg-sky-600/25"
              >
                <Check className="h-3.5 w-3.5" />
                <span>{activated ? "Profile Saved & Active for Dictation Studio" : "Activate Style Profile in Dictation Studio"}</span>
              </button>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
