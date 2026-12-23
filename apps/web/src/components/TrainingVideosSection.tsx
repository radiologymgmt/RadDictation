"use client";

import React, { useEffect, useState } from "react";
import { Captions, Clock, Download, PlayCircle, ShieldCheck, Sliders, Stethoscope } from "lucide-react";

type VideoKey = "radiologist" | "admin";

interface WalkthroughVideoItem {
  key: VideoKey;
  title: string;
  audience: string;
  durationLabel: string;
  voiceLabel: string;
  summary: string;
  mp4Url: string;
  vttUrl: string;
  posterUrl: string;
  highlights: string[];
}

const WALKTHROUGH_VIDEOS: WalkthroughVideoItem[] = [
  {
    key: "radiologist",
    title: "Radiologist Dictation & Worklist Walkthrough",
    audience: "Radiologists & Reading-Room Clinicians",
    durationLabel: "3:18 · 1080/720p HD",
    voiceLabel: "Narrated · English CC",
    summary:
      "End-to-end reading-room flow: select a scheduled study from your worklist, auto-match structured base templates (including MRI Abdomen & Pelvis), dictate hands-free across multiple organs with baseline override, filter out non-clinical ambient speech, apply sub-templates, and finalize RIS-ready reports using voice commands.",
    mp4Url: "/videos/raddictation-radiologist-walkthrough.mp4",
    vttUrl: "/videos/raddictation-radiologist-walkthrough.vtt",
    posterUrl: "/videos/raddictation-radiologist-walkthrough-poster.png",
    highlights: [
      "Scheduled exam worklist selection & automatic base template mapping",
      "Compact bubble controls (Mic, Diagnostic Displays, PACS & Prior, Log)",
      "Multi-clause dictation overriding normal baselines + ambient speech omission",
      "Voice commands: 'Create Impression', 'Accept Impression', 'Scratch that'",
    ],
  },
  {
    key: "admin",
    title: "Admin Console, Templates, Style Profiler & Interop",
    audience: "Radiology Administrators, PACS Managers & IT Operations",
    durationLabel: "3:17 · 1080/720p HD",
    voiceLabel: "Narrated · English CC",
    summary:
      "Complete administrative tour: operate the fail-closed Global AI Kill-Switch ($0.00 standby & timed auto-shutoff), manage structured base templates, enforce client-side DICOM PS3.15 de-identification on prior datasets, run the in-memory DLP Style Profiler, inspect HL7v2 ORU^R01 & FHIR R4 payloads, pair workstations, and audit provenance logs.",
    mp4Url: "/videos/raddictation-admin-walkthrough.mp4",
    vttUrl: "/videos/raddictation-admin-walkthrough.vtt",
    posterUrl: "/videos/raddictation-admin-walkthrough-poster.png",
    highlights: [
      "Fail-closed AI Kill-Switch, CDS Assist opt-in, and real-time spend telemetry",
      "Base Templates & client-side DICOM PS3.15 prior dataset scrubbing",
      "In-memory DLP Style Profiler extraction & HL7v2 / FHIR R4 export inspection",
      "2×2 PACS HUD calibration, workstation pairing tokens, and immutable Audit logs",
    ],
  },
];

export function TrainingVideosSection() {
  const [selectedKey, setSelectedKey] = useState<VideoKey>("radiologist");

  useEffect(() => {
    try {
      const params = new URLSearchParams(window.location.search);
      const requested = params.get("video");
      if (requested === "admin" || requested === "radiologist") {
        setSelectedKey(requested);
      }
    } catch {
      // ignore URL parsing errors
    }
  }, []);

  const active = WALKTHROUGH_VIDEOS.find((v) => v.key === selectedKey) ?? WALKTHROUGH_VIDEOS[0];

  return (
    <section
      id="training-videos"
      className="scroll-mt-24 rounded-xl border border-sky-500/30 bg-slate-900/75 p-5 shadow-lg shadow-slate-950/50"
    >
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-800 pb-4">
        <div className="space-y-1">
          <div className="inline-flex items-center gap-1.5 rounded-full border border-sky-500/40 bg-sky-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-sky-300">
            <PlayCircle className="h-3.5 w-3.5" />
            Training &amp; Walkthrough Videos · RadDictation by RadManagement LLC
          </div>
          <h2 className="text-lg font-bold tracking-tight text-white">Guided HD Role Walkthroughs</h2>
          <p className="max-w-3xl text-xs text-slate-400">
            Narrated 16:9 HD walkthroughs recorded with synthetic non-PHI data and synchronized English closed captions.
            Choose your role below to watch directly in-browser.
          </p>
        </div>

        {/* Role Video Switcher */}
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setSelectedKey("radiologist")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold transition ${
              selectedKey === "radiologist"
                ? "bg-sky-600 text-white shadow-sm shadow-sky-900/60"
                : "border border-slate-700 bg-slate-950 text-slate-300 hover:border-slate-600 hover:text-white"
            }`}
          >
            <Stethoscope className="h-3.5 w-3.5" />
            Radiologist Guide
          </button>
          <button
            type="button"
            onClick={() => setSelectedKey("admin")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold transition ${
              selectedKey === "admin"
                ? "bg-sky-600 text-white shadow-sm shadow-sky-900/60"
                : "border border-slate-700 bg-slate-950 text-slate-300 hover:border-slate-600 hover:text-white"
            }`}
          >
            <Sliders className="h-3.5 w-3.5" />
            Admin Console Guide
          </button>
        </div>
      </div>

      <div className="mt-5 grid grid-cols-1 items-start gap-5 lg:grid-cols-12">
        {/* Responsive 16:9 HTML5 Video Player */}
        <div className="lg:col-span-8">
          <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-950 shadow-inner">
            <video
              key={active.key}
              controls
              preload="metadata"
              playsInline
              poster={active.posterUrl}
              className="aspect-video w-full bg-slate-950 object-contain"
            >
              <source src={active.mp4Url} type="video/mp4" />
              <track kind="captions" src={active.vttUrl} srcLang="en" label="English" default />
              Your browser does not support embedded HTML5 video playback.
            </video>
          </div>
        </div>

        {/* Role Details & Key Chapters */}
        <div className="flex h-full flex-col justify-between space-y-4 rounded-xl border border-slate-800 bg-slate-950/70 p-4 lg:col-span-4">
          <div className="space-y-3">
            <div>
              <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-sky-400">
                {active.audience}
              </span>
              <h3 className="mt-1 text-sm font-bold text-white">{active.title}</h3>
            </div>

            <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
              <span className="inline-flex items-center gap-1 rounded-full border border-slate-800 bg-slate-900 px-2.5 py-0.5">
                <Clock className="h-3 w-3 text-sky-400" />
                {active.durationLabel}
              </span>
              <span className="inline-flex items-center gap-1 rounded-full border border-slate-800 bg-slate-900 px-2.5 py-0.5">
                <Captions className="h-3 w-3 text-emerald-400" />
                {active.voiceLabel}
              </span>
            </div>

            <p className="text-xs leading-relaxed text-slate-300">{active.summary}</p>

            <div className="space-y-1.5 border-t border-slate-800 pt-3">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Covered Workflows
              </div>
              <ul className="space-y-1.5 text-xs text-slate-300">
                {active.highlights.map((item) => (
                  <li key={item} className="flex items-start gap-2">
                    <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 border-t border-slate-800 pt-3">
            <a
              href={active.mp4Url}
              download
              className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-medium text-slate-200 transition hover:border-sky-500/50 hover:text-white"
            >
              <Download className="h-3.5 w-3.5" />
              Download MP4
            </a>
            <a
              href={active.vttUrl}
              download
              className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-medium text-slate-300 transition hover:border-slate-600 hover:text-white"
            >
              <Captions className="h-3.5 w-3.5" />
              Captions (.vtt)
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}
