"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { EditorContent, useEditor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import {
  AlertTriangle,
  CheckCircle2,
  Link2,
  Mic,
  MicOff,
  PlusCircle,
  Radio,
  Sparkles,
  Wifi,
  WifiOff,
} from "lucide-react";
import {
  apiFetch,
  type LongitudinalDeltaDto,
  type MarkingEventDto,
  type PriorMarkingDto,
  type QAFlagDto,
  type ReportTemplateDto,
} from "@/lib/api";
import { MeasurementTokenNode, QAWarningMark } from "@/lib/editor/measurementToken";
import { LoopbackAgentClient, type LoopbackConnectionState } from "@/lib/transport/loopbackWs";
import { useRuntimeFlags } from "./AppShell";

export function DictationWorkspace({ sessionId }: { sessionId: string }) {
  const { flagsEnv } = useRuntimeFlags();
  const aiOn = Boolean(flagsEnv?.effective_enabled);

  const [template, setTemplate] = useState<ReportTemplateDto | null>(null);
  const [markings, setMarkings] = useState<MarkingEventDto[]>([]);
  const [priors, setPriors] = useState<PriorMarkingDto[]>([]);
  const [qaFlags, setQaFlags] = useState<QAFlagDto[]>([]);
  const [activeTab, setActiveTab] = useState<"current" | "priors">("current");
  const [loopbackState, setLoopbackState] = useState<LoopbackConnectionState>("offline");
  const [lastLatencyMs, setLastLatencyMs] = useState<number | null>(null);
  const [dictationInput, setDictationInput] = useState("");
  const [micActive, setMicActive] = useState(false);
  const [disambiguationIds, setDisambiguationIds] = useState<string[]>([]);
  const [selectedMarkingId, setSelectedMarkingId] = useState<string | null>(null);
  const [statusNote, setStatusNote] = useState<string>("Ready — Local Deterministic Mode");

  const clientRef = useRef<LoopbackAgentClient | null>(null);

  const editor = useEditor({
    immediatelyRender: false,
    extensions: [StarterKit, MeasurementTokenNode, QAWarningMark],
    content: "<p><strong>CLINICAL INDICATION:</strong> Follow-up CT Chest, Abdomen, and Pelvis.</p><p><strong>FINDINGS:</strong></p>",
  });

  // Gracefully stop live mic stream if Admin flips AI_ENABLED OFF mid-session
  useEffect(() => {
    if (!aiOn && micActive) {
      setMicActive(false);
      setStatusNote("AI Assist turned OFF — switched cleanly to Local Deterministic Mode without data loss.");
    }
  }, [aiOn, micActive]);

  // Load initial CT CAP template, session markings, and verified priors
  const hydrateSession = useCallback(async () => {
    try {
      const [templates, verifiedPriors] = await Promise.all([
        apiFetch<ReportTemplateDto[]>("/api/v1/templates"),
        apiFetch<PriorMarkingDto[]>("/api/v1/priors?verified_only=true"),
      ]);
      const ctCap = templates.find((t) => t.template_id === "ct_cap_default") || templates[0] || null;
      setTemplate(ctCap);
      setPriors(verifiedPriors);

      try {
        const sessData = await apiFetch<{
          markings: MarkingEventDto[];
          qa_flags: QAFlagDto[];
        }>(`/api/v1/sessions/${sessionId}`);
        setMarkings(sessData.markings);
        setQaFlags(sessData.qa_flags);
      } catch {
        await apiFetch("/api/v1/sessions", {
          method: "POST",
          body: JSON.stringify({ modality_id: "CT_CAP", template_id: "ct_cap_default", demo_case_id: "ct_cap_case_01" }),
        });
      }
    } catch {
      setStatusNote("Orchestrator offline — local loopback capture & editor remain active.");
    }
  }, [sessionId]);

  useEffect(() => {
    hydrateSession();
  }, [hydrateSession]);

  // Connect local loopback WebSocket (<150ms path)
  useEffect(() => {
    const wsUrl = process.env.NEXT_PUBLIC_AGENT_WS_URL || "ws://127.0.0.1:8765/ws";
    const client = new LoopbackAgentClient(
      wsUrl,
      (ev, deliveryMs) => {
        setLastLatencyMs(ev.ocr_latency_ms ?? deliveryMs);
        setMarkings((prev) => {
          if (ev.event_type === "marking.deleted") {
            return prev.filter((m) => m.marking_id !== ev.marking_id);
          }
          const idx = prev.findIndex((m) => m.marking_id === ev.marking_id);
          if (idx >= 0) {
            const copy = [...prev];
            copy[idx] = ev;
            return copy;
          }
          return [...prev, ev];
        });
      },
      setLoopbackState
    );
    client.connect();
    clientRef.current = client;
    return () => client.disconnect();
  }, []);

  const insertMarkingToken = useCallback(
    async (marking: MarkingEventDto, deltaSummary: string | null = null, priorId: string | null = null) => {
      if (!editor) return;
      const se = marking.hud.series_number;
      const im = marking.hud.image_number;
      const citationText = se || im ? `Series ${se ?? "?"}, Image ${im ?? "?"}` : "";
      const displayText = marking.measurement?.raw_text || marking.user_label || marking.primitive_type;

      editor
        .chain()
        .focus()
        .insertContent({
          type: "measurementToken",
          attrs: {
            tokenId: `tok_${Date.now()}`,
            markingId: marking.marking_id,
            priorId,
            rawOcr: marking.measurement?.raw_text || displayText,
            canonicalMm: marking.measurement?.canonical_mm ?? null,
            displayText,
            series: se ?? null,
            image: im ?? null,
            quadrant: marking.quadrant,
            citationText,
            deltaSummary,
            qaStatus: "clean",
          },
        })
        .insertContent(" ")
        .run();

      setMarkings((prev) =>
        prev.map((m) =>
          m.marking_id === marking.marking_id
            ? { ...m, cited_in_report: true, linked_prior_id: priorId ?? m.linked_prior_id }
            : m
        )
      );
      try {
        await apiFetch(`/api/v1/sessions/${sessionId}/markings/${marking.marking_id}/cite`, { method: "POST" });
      } catch {
        // Offline safe
      }
    },
    [editor, sessionId]
  );

  const simulateLocalCaliperCapture = async (label: string, mm: number, series: number, image: number, side: "right" | "left") => {
    const t0 = performance.now();
    const ev: MarkingEventDto = {
      event_id: `evt_${Date.now()}`,
      event_type: "marking.created",
      session_id: sessionId,
      workstation_id: "ws_local_sim",
      sequence_num: markings.length + 1,
      client_ts_ms: Date.now(),
      marking_id: `mk_${Date.now()}`,
      quadrant: side === "right" ? "top_left" : "bottom_left",
      primitive_type: "linear_caliper",
      measurement: {
        raw_text: `${mm.toFixed(1)} mm`,
        display_value: mm,
        display_unit: "mm",
        canonical_mm: mm,
        confidence: 0.99,
      },
      user_label: label,
      hud: {
        series_number: series,
        image_number: image,
        study_date: "2026-12-10",
        study_context: "CURRENT",
        orientation_tags: { left_edge: "R", right_edge: "L" },
      },
      estimated_side: side,
      ocr_latency_ms: Math.round((performance.now() - t0 + 48) * 10) / 10,
      cited_in_report: false,
      linked_prior_id: null,
    };
    setMarkings((prev) => [...prev, ev]);
    setSelectedMarkingId(ev.marking_id);
    setLastLatencyMs(ev.ocr_latency_ms ?? 48);
    try {
      await apiFetch(`/api/v1/sessions/${sessionId}/markings`, {
        method: "POST",
        body: JSON.stringify(ev),
      });
    } catch {
      // Local state still updated
    }
  };

  const handleLinkPrior = async (prior: PriorMarkingDto) => {
    const target =
      markings.find((m) => m.marking_id === selectedMarkingId) ||
      [...markings].reverse().find((m) => m.hud.study_context !== "PRIOR");
    if (!target) {
      setStatusNote("Capture or select a CURRENT marking first before linking a prior.");
      return;
    }
    try {
      const delta = await apiFetch<LongitudinalDeltaDto>("/api/v1/longitudinal/link", {
        method: "POST",
        body: JSON.stringify({
          session_id: sessionId,
          current_marking_id: target.marking_id,
          prior_study_id: prior.study_id,
          prior_marking_id: prior.prior_marking_id,
        }),
      });
      await insertMarkingToken(target, delta.formatted_citation, prior.prior_marking_id);
      setStatusNote(`Linked prior ${prior.study_date}: ${delta.formatted_citation}`);
    } catch (err) {
      setStatusNote(err instanceof Error ? err.message : "Failed to link prior");
    }
  };

  const handleSubmitDictation = async () => {
    const text = dictationInput.trim();
    if (!text || !editor) return;

    if (text.toLowerCase().includes("insert normal ct cap")) {
      applyNormalCtCapMacro();
      setDictationInput("");
      return;
    }

    editor.chain().focus().insertContent(`<p>${text}</p>`).run();
    setDictationInput("");

    try {
      const res = await apiFetch<{
        transcript_event: {
          bound_marking_ids: string[];
          requires_disambiguation: boolean;
          candidate_marking_ids: string[];
        };
        qa_flags: QAFlagDto[];
      }>("/api/v1/dictation/bind-and-qa", {
        method: "POST",
        body: JSON.stringify({ session_id: sessionId, text }),
      });

      if (res.transcript_event.requires_disambiguation) {
        setDisambiguationIds(res.transcript_event.candidate_marking_ids);
        setStatusNote("Multiple unlinked calipers detected in window — choose one below to bind.");
      } else {
        setDisambiguationIds([]);
      }
      if (res.qa_flags.length > 0) {
        setQaFlags((prev) => [...res.qa_flags, ...prev]);
      }
    } catch {
      // Editor already inserted text locally
    }
  };

  const handleResolveFlag = async (flag: QAFlagDto, resolution: "accept_caliper" | "keep_dictated") => {
    if (resolution === "accept_caliper" && flag.caliper_display && editor) {
      editor.chain().focus().insertContent(` [Verified Caliper: ${flag.caliper_display}] `).run();
    }
    setQaFlags((prev) => prev.map((f) => (f.flag_id === flag.flag_id ? { ...f, resolution } : f)));
    try {
      await apiFetch(`/api/v1/sessions/${sessionId}/qa/${flag.flag_id}/resolve`, {
        method: "POST",
        body: JSON.stringify({ resolution }),
      });
    } catch {
      // Local state updated
    }
  };

  const applyNormalCtCapMacro = () => {
    if (!editor || !template) return;
    const html = template.sections
      .map((s) => `<p><strong>${s.title}:</strong> ${s.default_normal_text}</p>`)
      .join("");
    editor.chain().focus().insertContent(html).run();
    setStatusNote("Applied 'Insert normal CT CAP' deterministic template macro.");
  };

  const runPreSignoffCheck = async () => {
    try {
      const res = await apiFetch<{ unreferenced_flags: QAFlagDto[] }>(
        `/api/v1/sessions/${sessionId}/qa/pre-signoff`,
        { method: "POST" }
      );
      if (res.unreferenced_flags.length === 0) {
        setStatusNote("Pre-signoff QA clean: all CURRENT calipers are cited in the report.");
      } else {
        setQaFlags((prev) => [...res.unreferenced_flags, ...prev]);
        setStatusNote(`${res.unreferenced_flags.length} unreferenced CURRENT caliper(s) flagged.`);
      }
    } catch {
      setStatusNote("Unable to run cloud pre-signoff check while orchestrator is offline.");
    }
  };

  const pendingFlags = useMemo(() => qaFlags.filter((f) => f.resolution === "pending"), [qaFlags]);

  return (
    <div className="mx-auto grid max-w-[1600px] grid-cols-1 gap-4 p-4 lg:grid-cols-12">
      {/* LEFT PANE — Structured TipTap Report Editor */}
      <section className="flex flex-col gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 lg:col-span-7">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
          <div>
            <h1 className="text-base font-bold text-white">
              {template?.name || "CT Chest, Abdomen, and Pelvis (CT CAP)"}
            </h1>
            <p className="text-xs text-slate-400">
              Session: <span className="font-mono text-slate-300">{sessionId}</span> · Hover any
              green measurement token for raw OCR &amp; (Series, Image) provenance.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={applyNormalCtCapMacro}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
            >
              <Sparkles className="h-3.5 w-3.5 text-sky-400" />
              Insert Normal CT CAP
            </button>
            <button
              type="button"
              onClick={runPreSignoffCheck}
              className="inline-flex items-center gap-1.5 rounded-md bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-500"
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              Pre-Signoff QA
            </button>
          </div>
        </div>

        {/* Multi-Caliper Disambiguation Prompt */}
        {disambiguationIds.length > 1 && (
          <div className="rounded-lg border border-sky-500/40 bg-sky-500/10 p-3 text-xs">
            <p className="font-semibold text-sky-200">
              Multiple unlinked calipers found in bidirectional window (-15s to +5s). Select marking to insert:
            </p>
            <div className="mt-2 flex flex-wrap gap-2">
              {disambiguationIds.map((id) => {
                const mk = markings.find((m) => m.marking_id === id);
                if (!mk) return null;
                return (
                  <button
                    key={id}
                    type="button"
                    onClick={() => {
                      insertMarkingToken(mk);
                      setDisambiguationIds([]);
                    }}
                    className="rounded border border-sky-400/50 bg-slate-900 px-2.5 py-1 font-mono text-sky-200 hover:bg-sky-600/30"
                  >
                    {mk.measurement?.raw_text} (Se {mk.hud.series_number}, Im {mk.hud.image_number})
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {/* Inline Non-Blocking Transcription QA Badges */}
        {pendingFlags.length > 0 && (
          <div className="space-y-2">
            {pendingFlags.map((flag) => (
              <div
                key={flag.flag_id}
                className={`flex flex-wrap items-center justify-between gap-2 rounded-lg border p-2.5 text-xs ${
                  flag.severity === "soft_notice"
                    ? "border-sky-500/40 bg-sky-500/10 text-sky-200"
                    : "border-amber-500/50 bg-amber-500/10 text-amber-200"
                }`}
              >
                <div className="flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{flag.message}</span>
                </div>
                <div className="flex items-center gap-1.5">
                  {flag.caliper_display && (
                    <button
                      type="button"
                      onClick={() => handleResolveFlag(flag, "accept_caliper")}
                      className="rounded bg-emerald-600 px-2 py-1 text-[11px] font-semibold text-white hover:bg-emerald-500"
                    >
                      Accept Caliper ({flag.caliper_display})
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => handleResolveFlag(flag, "keep_dictated")}
                    className="rounded border border-slate-600 bg-slate-900 px-2 py-1 text-[11px] font-medium text-slate-200 hover:bg-slate-800"
                  >
                    Keep Dictated Text
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* TipTap Rich-Text Structured Report Surface */}
        <div className="min-h-[360px] flex-1 rounded-lg border border-slate-800 bg-slate-950 p-4 text-sm leading-relaxed text-slate-100">
          <EditorContent editor={editor} />
        </div>

        {/* Voice Dictation & Deterministic Keyboard Fallback Bar */}
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-800 bg-slate-950 p-2.5">
          <button
            type="button"
            disabled={!aiOn}
            onClick={() => setMicActive((v) => !v)}
            title={aiOn ? "Toggle Cloud Speech-to-Text V2 streaming" : "Enable Global AI toggle to use streaming voice"}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-2 text-xs font-semibold transition ${
              micActive
                ? "bg-rose-600 text-white"
                : aiOn
                  ? "bg-emerald-600 text-white hover:bg-emerald-500"
                  : "cursor-not-allowed bg-slate-800 text-slate-500"
            }`}
          >
            {micActive ? <Mic className="h-3.5 w-3.5 animate-pulse" /> : <MicOff className="h-3.5 w-3.5" />}
            {aiOn ? (micActive ? "Listening (STT V2)" : "Start Mic") : "Mic Locked ($0 Standby)"}
          </button>

          <input
            type="text"
            value={dictationInput}
            onChange={(e) => setDictationInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") handleSubmitDictation();
            }}
            placeholder="Dictate or type finding (e.g. 'Right upper lobe nodule measures 15.4 mm' to test QA)..."
            className="flex-1 rounded-md border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
          />
          <button
            type="button"
            onClick={handleSubmitDictation}
            className="rounded-md bg-sky-600 px-3 py-2 text-xs font-semibold text-white hover:bg-sky-500"
          >
            Insert &amp; Check QA
          </button>
        </div>

        <p className="text-[11px] text-slate-400">{statusNote}</p>
      </section>

      {/* RIGHT PANE — Live Markings & Verified Longitudinal Priors Sidecar */}
      <aside className="flex flex-col gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 lg:col-span-5">
        {/* Status Banner */}
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-xs">
          <div className="flex items-center gap-2">
            {loopbackState === "connected" ? (
              <Wifi className="h-4 w-4 text-emerald-400" />
            ) : (
              <WifiOff className="h-4 w-4 text-slate-500" />
            )}
            <span className="font-medium text-slate-200">
              Local Agent: {loopbackState}
            </span>
            {lastLatencyMs !== null && (
              <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[11px] text-emerald-300">
                {lastLatencyMs.toFixed(1)} ms
              </span>
            )}
          </div>
          <span className="inline-flex items-center gap-1 font-mono text-[11px] text-slate-400">
            <Radio className="h-3 w-3 text-sky-400" />
            {flagsEnv?.flags.active_modality || "CT_CAP"}
          </span>
        </div>

        {/* Quick Demo Caliper Triggers (works even without desktop agent running) */}
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => simulateLocalCaliperCapture("RUL pulmonary nodule", 18.4, 4, 112, "right")}
            className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2 py-1 text-[11px] text-slate-200 hover:bg-slate-700"
          >
            <PlusCircle className="h-3 w-3 text-amber-400" />
            Sim: RUL 18.4 mm (Se 4, Im 112)
          </button>
          <button
            type="button"
            onClick={() => simulateLocalCaliperCapture("Segment VII hepatic cyst", 21.4, 5, 214, "right")}
            className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2 py-1 text-[11px] text-slate-200 hover:bg-slate-700"
          >
            <PlusCircle className="h-3 w-3 text-cyan-400" />
            Sim: Liver 21.4 mm (Se 5, Im 214)
          </button>
        </div>

        {/* Tabs */}
        <div className="grid grid-cols-2 gap-1 rounded-lg bg-slate-950 p-1 text-xs">
          <button
            type="button"
            onClick={() => setActiveTab("current")}
            className={`rounded-md py-1.5 font-semibold transition ${
              activeTab === "current" ? "bg-sky-600 text-white" : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Current Markings ({markings.length})
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("priors")}
            className={`rounded-md py-1.5 font-semibold transition ${
              activeTab === "priors" ? "bg-sky-600 text-white" : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Verified Priors ({priors.length})
          </button>
        </div>

        {/* Tab 1: Current Session Markings */}
        {activeTab === "current" ? (
          <div className="flex-1 space-y-2 overflow-y-auto">
            {markings.length === 0 ? (
              <div className="rounded-lg border border-dashed border-slate-800 p-6 text-center text-xs text-slate-500">
                Draw a caliper in the 2×2 PACS viewer (or click a Sim button above) to capture markings in &lt;150ms.
              </div>
            ) : (
              markings.map((m) => {
                const selected = selectedMarkingId === m.marking_id;
                return (
                  <div
                    key={m.marking_id}
                    onClick={() => setSelectedMarkingId(m.marking_id)}
                    className={`cursor-pointer rounded-lg border p-3 transition ${
                      selected
                        ? "border-sky-500 bg-sky-500/10"
                        : "border-slate-800 bg-slate-950/80 hover:border-slate-700"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-sm font-bold text-amber-300">
                        {m.measurement?.raw_text || m.user_label || m.primitive_type}
                      </span>
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                          m.cited_in_report
                            ? "bg-emerald-500/20 text-emerald-300"
                            : "bg-slate-800 text-slate-400"
                        }`}
                      >
                        {m.cited_in_report ? "Cited" : "Uncited"}
                      </span>
                    </div>
                    <div className="mt-1 flex flex-wrap gap-x-3 text-[11px] text-slate-400">
                      <span>Se {m.hud.series_number ?? "?"}, Im {m.hud.image_number ?? "?"}</span>
                      <span>Quadrant: {m.quadrant}</span>
                      <span>Side: {m.estimated_side}</span>
                    </div>
                    <div className="mt-2 flex items-center gap-2">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          insertMarkingToken(m);
                        }}
                        className="rounded bg-slate-800 px-2 py-1 text-[11px] font-medium text-sky-300 hover:bg-slate-700"
                      >
                        Insert Token at Cursor
                      </button>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        ) : (
          /* Tab 2: Verified Prior Study Markings */
          <div className="flex-1 space-y-2 overflow-y-auto">
            {priors.map((p) => (
              <div
                key={p.prior_marking_id}
                className="rounded-lg border border-slate-800 bg-slate-950/80 p-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-white">
                    {p.user_label || p.anatomy_section || "Prior Marking"}
                  </span>
                  <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-medium text-emerald-300">
                    Verified ({p.extraction_method})
                  </span>
                </div>
                <div className="mt-1 font-mono text-sm font-bold text-cyan-300">
                  {p.measurement.raw_text}
                </div>
                <div className="mt-1 text-[11px] text-slate-400">
                  Exam: {p.study_date} · Se {p.series_number ?? "?"}, Im {p.image_number ?? "?"}
                </div>
                <button
                  type="button"
                  onClick={() => handleLinkPrior(p)}
                  className="mt-2 inline-flex items-center gap-1.5 rounded bg-sky-600/20 px-2.5 py-1 text-[11px] font-semibold text-sky-300 border border-sky-500/40 hover:bg-sky-600/30"
                >
                  <Link2 className="h-3 w-3" />
                  Link to Active Finding &amp; Compute Delta
                </button>
              </div>
            ))}
          </div>
        )}
      </aside>
    </div>
  );
}
