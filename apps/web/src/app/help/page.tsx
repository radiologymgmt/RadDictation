"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Copy,
  Database,
  FileText,
  HelpCircle,
  Lightbulb,
  Send,
  ShieldCheck,
  Stethoscope,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { TrainingVideosSection } from "@/components/TrainingVideosSection";

type HelpTab = "usage" | "templates" | "priors" | "suggestions";

type SuggestionCategory =
  | "workflow"
  | "templates"
  | "priors_upload"
  | "calibration"
  | "qa_rules"
  | "other";

interface SuggestionDto {
  suggestion_id: string;
  category: SuggestionCategory;
  title: string;
  description: string;
  submitted_by: string;
  page_context?: string | null;
  status: "submitted" | "reviewed" | "planned";
  created_at?: string | null;
}

const CATEGORY_LABELS: Record<SuggestionCategory, string> = {
  workflow: "Clinical Workflow & Dictation",
  templates: "Templates & Voice Macros",
  priors_upload: "Prior Studies & De-ID Upload",
  calibration: "2x2 PACS HUD Calibration",
  qa_rules: "Non-SaMD QA Rules",
  other: "Other / General",
};

export default function HelpPage() {
  const [activeTab, setActiveTab] = useState<HelpTab>("usage");
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  // Suggestion form state
  const [category, setCategory] = useState<SuggestionCategory>("workflow");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitMessage, setSubmitMessage] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [suggestions, setSuggestions] = useState<SuggestionDto[]>([]);

  const loadSuggestions = useCallback(async () => {
    try {
      const items = await apiFetch<SuggestionDto[]>("/api/v1/suggestions?limit=50");
      setSuggestions(items);
    } catch {
      // Offline or unseeded fallback
    }
  }, []);

  useEffect(() => {
    loadSuggestions();
  }, [loadSuggestions]);

  const copySnippet = async (key: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(null), 1800);
    } catch {
      // Clipboard unavailable
    }
  };

  const handleSubmitSuggestion = async (e: React.FormEvent) => {
    e.preventDefault();
    if (title.trim().length < 3 || description.trim().length < 5) {
      setSubmitMessage({
        kind: "err",
        text: "Please enter a brief title (at least 3 characters) and details (at least 5 characters).",
      });
      return;
    }

    setSubmitting(true);
    setSubmitMessage(null);
    try {
      const created = await apiFetch<SuggestionDto>("/api/v1/suggestions", {
        method: "POST",
        body: JSON.stringify({
          category,
          title: title.trim(),
          description: description.trim(),
          page_context: "/help",
        }),
      });
      setSuggestions((prev) => [created, ...prev]);
      setTitle("");
      setDescription("");
      setSubmitMessage({
        kind: "ok",
        text: "Thank you — your suggestion has been saved to Firestore and logged for the RadScribe team.",
      });
    } catch (err) {
      setSubmitMessage({
        kind: "err",
        text: err instanceof Error ? err.message : "Could not submit suggestion right now.",
      });
    } finally {
      setSubmitting(false);
    }
  };

  const tabs: Array<{ id: HelpTab; label: string; icon: React.ComponentType<{ className?: string }> }> = [
    { id: "usage", label: "How to Use RadScribe", icon: Stethoscope },
    { id: "templates", label: "Building Templates & Macros", icon: FileText },
    { id: "priors", label: "Uploading Prior Studies & Reports", icon: Database },
    { id: "suggestions", label: "Suggestions & Feedback", icon: Lightbulb },
  ];

  const sampleTemplateJson = `{
  "template_id": "cta_chest_pe",
  "name": "CTA Chest — Pulmonary Embolism",
  "modality_id": "CT_CAP",
  "sections": [
    {
      "section_key": "pulmonary_arteries",
      "title": "Pulmonary Arteries",
      "default_normal_text": "No central or segmental pulmonary embolism. Main pulmonary artery is normal in caliber.",
      "placeholder_tag": "{{finding.pulmonary_arteries}}",
      "order": 1
    }
  ]
}`;

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      {/* Training & Walkthrough Videos Section */}
      <TrainingVideosSection />

      {/* Header Banner */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full border border-sky-500/40 bg-sky-500/10 px-3 py-1 text-xs font-medium text-sky-300">
              <HelpCircle className="h-3.5 w-3.5" />
              RadScribe User Guide &amp; Feedback Center
            </div>
            <h1 className="text-2xl font-bold tracking-tight text-white">Help &amp; Documentation</h1>
            <p className="max-w-3xl text-xs leading-relaxed text-slate-400">
              Learn how to dictate with real-time 2×2 PACS marking capture, author custom structured
              report templates &amp; voice macros, safely de-identify and upload prior studies/reports
              for longitudinal learning, and share workflow suggestions directly with the product team.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setActiveTab("suggestions")}
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-sky-500"
          >
            <Lightbulb className="h-3.5 w-3.5" />
            Submit a Suggestion
          </button>
        </div>

        {/* Navigation Tabs */}
        <div className="mt-5 flex flex-wrap gap-2 border-t border-slate-800 pt-4">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold transition ${
                  active
                    ? "border border-sky-500/50 bg-sky-600/20 text-sky-200"
                    : "border border-slate-800 bg-slate-950 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {tab.label}
              </button>
            );
          })}
        </div>
      </section>

      {/* TAB 1: HOW TO USE THE APPLICATION */}
      {activeTab === "usage" && (
        <div className="space-y-4">
          <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-4 text-xs text-emerald-200">
            <div className="flex items-center gap-2 font-semibold">
              <ShieldCheck className="h-4 w-4 text-emerald-400" />
              Strictly Non-SaMD Regulatory Boundary
            </div>
            <p className="mt-1 leading-relaxed text-emerald-100/80">
              RadScribe is a passive administrative scribe and longitudinal indexer. It only captures,
              normalizes, and formats markings and text explicitly created by the human radiologist—it
              never runs autonomous pathology detection (CADe/CADx), never draws synthetic calipers,
              and only raises non-blocking transcription verification flags.
            </p>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
              <h2 className="text-sm font-bold text-white">1. Global AI Kill-Switch (Standby vs. Live Mode)</h2>
              <ul className="space-y-2 text-xs leading-relaxed text-slate-300">
                <li>
                  • <strong>Standby Mode (AI OFF — $0.00 Cloud AI):</strong> All calls to Vertex AI
                  and Cloud Speech-to-Text V2 are blocked fail-closed at the gateway. Local 2×2 caliper
                  capture, ONNX OCR, TipTap tokens, longitudinal prior math, and template macros run at
                  zero cloud AI cost.
                </li>
                <li>
                  • <strong>Live Demo Mode (AI ON):</strong> Click <em>Enable Live AI</em> in the top bar
                  or <Link href="/dashboard" className="text-sky-400 underline">Dashboard</Link> and choose
                  an auto-shutoff duration (30 / 60 / 120 min). Cloud STT V2 voice dictation and flattened
                  prior image extraction unlock until the UTC timer expires or you click <em>Kill AI Now</em>.
                </li>
              </ul>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
              <h2 className="text-sm font-bold text-white">2. Capturing &amp; Inserting 2×2 PACS Markings</h2>
              <ul className="space-y-2 text-xs leading-relaxed text-slate-300">
                <li>
                  • Open the <Link href="/session/demo_session_01" className="text-sky-400 underline">Dictation Workspace</Link>.
                  Each caliper, bidirectional measurement, ROI, or arrow drawn in your calibrated 2×2 PACS
                  streams to the <strong>Current Markings</strong> sidecar in under 150 ms.
                </li>
                <li>
                  • Click <strong>Insert Token at Cursor</strong> (or trigger a demo caliper via the
                  <em> Sim</em> buttons) to drop a structured green chip into the TipTap editor. Hover any
                  chip to inspect raw OCR, Series/Image, and viewport quadrant provenance.
                </li>
              </ul>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
              <h2 className="text-sm font-bold text-white">3. Linking Verified Priors &amp; Longitudinal Math</h2>
              <ul className="space-y-2 text-xs leading-relaxed text-slate-300">
                <li>
                  • Select a <strong>CURRENT</strong> marking in the right sidecar, switch to the{" "}
                  <strong>Verified Priors</strong> tab, and click <strong>Link to Active Finding</strong>.
                </li>
                <li>
                  • RadScribe normalizes mixed units (<code>cm</code> ↔ <code>mm</code>), handles
                  bidirectional pairs, guards against zero priors, and inserts standardized delta citations
                  such as <code>(Series 4, Image 112; previously 14.2 mm on 2025-06-14, +29.6%)</code>.
                </li>
              </ul>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
              <h2 className="text-sm font-bold text-white">4. Transcription QA &amp; Workstation Pairing</h2>
              <ul className="space-y-2 text-xs leading-relaxed text-slate-300">
                <li>
                  • When dictated numbers differ from captured calipers (beyond your configured mm
                  tolerance) or contradict centroid-derived laterality, non-blocking banners let you click{" "}
                  <strong>Accept Caliper</strong> or <strong>Keep Dictated Text</strong>.
                </li>
                <li>
                  • Run <strong>Pre-Signoff QA</strong> to catch uncited CURRENT calipers before sign-off.
                  To connect a desktop PACS workstation, generate a 5-minute single-use code under{" "}
                  <Link href="/users" className="text-sky-400 underline">Users &amp; Pairing</Link> and
                  calibrate viewport boxes in{" "}
                  <Link href="/modalities" className="text-sky-400 underline">Modalities &amp; HUD</Link>.
                </li>
              </ul>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
              <h2 className="text-sm font-bold text-white">5. Dual-Monitor PACS Capture, WebHID &amp; Hotkeys</h2>
              <ul className="space-y-2 text-xs leading-relaxed text-slate-300">
                <li>
                  • Under <strong>Diagnostic Displays</strong> in the Dictation Workspace, switch live between{" "}
                  <strong>Monitor 1</strong>, <strong>Monitor 2</strong>, or <strong>Both</strong> without restarting
                  the desktop agent. Calibrate each monitor independently under{" "}
                  <Link href="/modalities" className="text-sky-400 underline">Modalities &amp; HUD</Link>.
                </li>
                <li>
                  • Pair Philips SpeechMike, Nuance PowerMic, or Infinity USB foot pedals under{" "}
                  <strong>Macros &amp; HW</strong>, or use hotkeys: <code>F9</code> (Mic), <code>F8</code> (Scratch That),{" "}
                  <code>F10</code> (Draft Impression), and <code>Ctrl+Shift+C</code> (Copy RIS Report).
                </li>
              </ul>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
              <h2 className="text-sm font-bold text-white">6. CSV Worklist, Style Profiler &amp; HL7 / FHIR Export</h2>
              <ul className="space-y-2 text-xs leading-relaxed text-slate-300">
                <li>
                  • Upload a CSV exam schedule in the left rail to 1-click switch templates, patient sex/age,
                  indication, and prior summaries—with mid-dictation template carryover if findings exist.
                </li>
                <li>
                  • Extract personal phrasing and unit rules safely under{" "}
                  <Link href="/profiler" className="text-sky-400 underline">Style Profiler</Link> (in-memory DLP PHI scrubbing)
                  and export deterministic <code>ORU^R01</code> / FHIR R4 payloads under{" "}
                  <Link href="/interop" className="text-sky-400 underline">HL7 / FHIR</Link>.
                </li>
              </ul>
            </div>
          </div>

          <div className="flex flex-wrap gap-3">
            <Link
              href="/session/demo_session_01"
              className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-500"
            >
              Open Dictation Workspace <ArrowRight className="h-3.5 w-3.5" />
            </Link>
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-4 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800"
            >
              Open AI Kill-Switch Dashboard <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </div>
      )}

      {/* TAB 2: HOW TO BUILD TEMPLATES & MACROS */}
      {activeTab === "templates" && (
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-bold text-white">Designing Structured Templates &amp; Voice Macros</h2>
              <Link
                href="/templates"
                className="inline-flex items-center gap-1.5 rounded bg-sky-600/20 px-3 py-1.5 text-xs font-semibold text-sky-300 border border-sky-500/40 hover:bg-sky-600/30"
              >
                Go to Templates Manager <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>

            <ol className="space-y-3 text-xs leading-relaxed text-slate-300 list-decimal pl-5">
              <li>
                <strong>Organize into Ordered Anatomical Sections:</strong> Every template defines
                ordered sections (e.g., CT CAP ships with 10 standard sections from{" "}
                <code>lungs_airways</code> to <code>bones_soft_tissues</code>), each with a unique{" "}
                <code>section_key</code>, display <code>title</code>, and unremarkable{" "}
                <code>default_normal_text</code> boilerplate.
              </li>
              <li>
                <strong>Use Deterministic Placeholder Tags:</strong> Placeholders bind captured markings
                and verified prior comparisons cleanly without free-form LLM rewriting:
                <div className="mt-2 grid gap-2 sm:grid-cols-3">
                  {[
                    { tag: "{{finding.<section_key>}}", desc: "Routes active finding & tokens into the named section" },
                    { tag: "{{citation.series_image}}", desc: "Inserts (Series X, Image Y) per radiologist syntax preference" },
                    { tag: "{{prior.delta_summary}}", desc: "Inserts unit-normalized longitudinal delta & prior date" },
                  ].map((item) => (
                    <div key={item.tag} className="rounded-lg border border-slate-800 bg-slate-950 p-2.5">
                      <code className="text-[11px] font-bold text-sky-300">{item.tag}</code>
                      <p className="mt-1 text-[11px] text-slate-400">{item.desc}</p>
                    </div>
                  ))}
                </div>
              </li>
              <li>
                <strong>Attach Voice &amp; Keyboard Macros:</strong> Configure trigger phrases and
                hotkeys such as <em>&ldquo;Insert normal CT CAP&rdquo;</em> (<code>Ctrl+Shift+N</code>)
                to populate default normal text for unannotated sections, or <em>&ldquo;Insert measurement&rdquo;</em>{" "}
                (<code>Ctrl+Shift+M</code>) to insert the latest unlinked caliper.
              </li>
              <li>
                <strong>Expand to New Modalities:</strong> Register new protocols (<code>CT_NEURO</code>,{" "}
                <code>CTA</code>, <code>MRI_BRAIN</code>, <code>ULTRASOUND_ABD</code>, <code>XRAY</code>) in{" "}
                <Link href="/modalities" className="text-sky-400 underline">Modalities &amp; HUD</Link> with
                custom HUD regex rules and anatomical routing keyword dictionaries, then link your template via{" "}
                <code>default_template_id</code>.
              </li>
            </ol>

            <div className="space-y-2 pt-2">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-slate-300">Example Custom Template Payload (POST /api/v1/templates)</span>
                <button
                  type="button"
                  onClick={() => copySnippet("tpl", sampleTemplateJson)}
                  className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
                >
                  <Copy className="h-3 w-3" />
                  {copiedKey === "tpl" ? "Copied!" : "Copy JSON"}
                </button>
              </div>
              <pre className="overflow-x-auto rounded-lg border border-slate-800 bg-slate-950 p-3 text-[11px] text-slate-300">
                {sampleTemplateJson}
              </pre>
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: HOW TO UPLOAD PRIOR REPORTS & STUDIES FOR LEARNING */}
      {activeTab === "priors" && (
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-bold text-white">
                Uploading Prior Studies &amp; Reports for Longitudinal Indexing &amp; Learning Demos
              </h2>
              <Link
                href="/datasets"
                className="inline-flex items-center gap-1.5 rounded bg-sky-600/20 px-3 py-1.5 text-xs font-semibold text-sky-300 border border-sky-500/40 hover:bg-sky-600/30"
              >
                Open Datasets Uploader <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>

            <div className="grid gap-3 md:grid-cols-2">
              <div className="rounded-lg border border-emerald-500/30 bg-slate-950 p-4 text-xs space-y-1.5">
                <div className="font-bold text-emerald-300">Preferred Path: DICOM SR / DICOM GSPS (.dcm)</div>
                <p className="text-slate-300 leading-relaxed">
                  Parsed natively and deterministically on the backend at <strong>$0.00 AI cost</strong>{" "}
                  with zero hallucination risk. Extracts TID 1500 structured measurements and GSPS graphic
                  callouts while preserving exact units (<code>mm</code>, <code>cm</code>, <code>HU</code>).
                </p>
              </div>
              <div className="rounded-lg border border-amber-500/30 bg-slate-950 p-4 text-xs space-y-1.5">
                <div className="font-bold text-amber-300">Fallback Path: Burned-In Prior Key Images (.png / .jpg)</div>
                <p className="text-slate-300 leading-relaxed">
                  When DICOM SR/GSPS is unavailable, enable the Global AI Kill-Switch to extract existing
                  burned-in human calipers and HUD metadata via Vertex AI <code>gemini-2.5-flash</code>{" "}
                  Structured Outputs (strictly forbidding diagnostic impressions).
                </p>
              </div>
            </div>

            <ol className="space-y-3 text-xs leading-relaxed text-slate-300 list-decimal pl-5">
              <li>
                <strong>Assign a De-Identified Study ID:</strong> Open{" "}
                <Link href="/datasets" className="text-sky-400 underline">Datasets</Link> and enter a
                non-PHI study identifier (e.g., <code>prior_ct_cap_2025_06_14</code>).
              </li>
              <li>
                <strong>Run Automatic Client-Side De-Identification (Before Upload):</strong> When you select
                a <code>.dcm</code> file, RadScribe executes a browser-side{" "}
                <strong>DICOM PS3.15 Basic Confidentiality Profile scrubber</strong> before a single byte
                leaves your workstation—wiping <code>PatientName</code>, <code>PatientID</code>,{" "}
                <code>PatientBirthDate</code>, <code>AccessionNumber</code>, <code>InstitutionName</code>,{" "}
                <code>ReferringPhysicianName</code>, odd-group private vendor tags, and deterministically
                remapping Study/Series/SOP UIDs. For <code>.png/.jpg</code> screenshots, RadScribe masks
                top-corner PHI banners in an HTML5 Canvas and requires visual confirmation prior to upload.
              </li>
              <li>
                <strong>Review &amp; Sign Off in the Extraction Verification Inspector:</strong> Every newly
                indexed AI marking starts with <code>verified = false</code> and is strictly blocked from
                clinical linking (HTTP 422). Inspect the extracted measurement, label, and Series/Image
                reference, then click <strong>Verify &amp; Approve</strong> to record your user ID and
                timestamp (<code>verified_by</code>, <code>verified_at</code>).
              </li>
              <li>
                <strong>Link into Demo Presets &amp; Longitudinal Reports:</strong> Once verified, the prior
                markings appear immediately in the <strong>Verified Priors</strong> sidecar tab during active
                dictation sessions and can be grouped with prior report summaries into named Demo Case Presets.
              </li>
            </ol>
          </div>
        </div>
      )}

      {/* TAB 4: SUGGESTIONS & FEEDBACK */}
      {activeTab === "suggestions" && (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Submission Form */}
          <form
            onSubmit={handleSubmitSuggestion}
            className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/60 p-5 lg:col-span-6"
          >
            <div>
              <h2 className="text-base font-bold text-white flex items-center gap-2">
                <Lightbulb className="h-4 w-4 text-amber-400" />
                Submit a Suggestion
              </h2>
              <p className="mt-1 text-xs text-slate-400">
                Share ideas for new CT/MRI/US templates, PACS HUD profiles, voice macros, QA rules, or
                dictation shortcuts. Do not include patient PHI in suggestions.
              </p>
            </div>

            <div className="space-y-1.5 text-xs">
              <label htmlFor="suggestion-category" className="block font-medium text-slate-300">
                Category
              </label>
              <select
                id="suggestion-category"
                value={category}
                onChange={(e) => setCategory(e.target.value as SuggestionCategory)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white focus:border-sky-500 focus:outline-none"
              >
                {Object.entries(CATEGORY_LABELS).map(([val, label]) => (
                  <option key={val} value={val}>
                    {label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5 text-xs">
              <label htmlFor="suggestion-title" className="block font-medium text-slate-300">
                Suggestion Title
              </label>
              <input
                id="suggestion-title"
                type="text"
                required
                minLength={3}
                maxLength={160}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. Add Fleischner 2017 follow-up boilerplate macro for pulmonary nodules"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
              />
            </div>

            <div className="space-y-1.5 text-xs">
              <label htmlFor="suggestion-desc" className="block font-medium text-slate-300">
                Details &amp; Workflow Context
              </label>
              <textarea
                id="suggestion-desc"
                required
                minLength={5}
                maxLength={4000}
                rows={5}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Describe what would save time during reading sessions, PACS vendor details, or desired template fields..."
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
              />
            </div>

            {submitMessage && (
              <div
                className={`rounded-lg border p-3 text-xs ${
                  submitMessage.kind === "ok"
                    ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
                    : "border-rose-500/40 bg-rose-500/10 text-rose-200"
                }`}
              >
                {submitMessage.text}
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-2 rounded-lg bg-sky-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-sky-500 disabled:opacity-50"
            >
              <Send className="h-3.5 w-3.5" />
              {submitting ? "Submitting..." : "Submit Suggestion"}
            </button>
          </form>

          {/* Recent Team Suggestions Feed */}
          <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/50 p-5 lg:col-span-6">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold text-white flex items-center gap-2">
                <BookOpen className="h-4 w-4 text-sky-400" />
                Recent Suggestions ({suggestions.length})
              </h2>
              <span className="text-[11px] text-slate-400">Stored in Firestore</span>
            </div>

            {suggestions.length === 0 ? (
              <div className="rounded-lg border border-dashed border-slate-800 p-6 text-center text-xs text-slate-500">
                No suggestions submitted yet. Use the form on the left to share the first improvement idea.
              </div>
            ) : (
              <div className="max-h-[440px] space-y-2.5 overflow-y-auto pr-1">
                {suggestions.map((s) => (
                  <div
                    key={s.suggestion_id}
                    className="rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs space-y-1.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-white">{s.title}</span>
                      <span className="inline-flex items-center gap-1 rounded bg-emerald-500/15 px-2 py-0.5 text-[10px] font-medium text-emerald-300">
                        <CheckCircle2 className="h-3 w-3" />
                        {s.status}
                      </span>
                    </div>
                    <p className="text-[11px] leading-relaxed text-slate-300">{s.description}</p>
                    <div className="flex flex-wrap items-center gap-2 pt-1 text-[10px] text-slate-500">
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 text-sky-300">
                        {CATEGORY_LABELS[s.category] || s.category}
                      </span>
                      <span>By: {s.submitted_by}</span>
                      {s.created_at && <span>· {new Date(s.created_at).toLocaleString()}</span>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
