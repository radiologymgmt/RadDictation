"use client";

import React, { useEffect, useMemo, useState, type ChangeEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Calendar,
  Check,
  Download,
  FileText,
  Monitor,
  PlayCircle,
  Search,
  Sparkles,
  Stethoscope,
  Trash2,
  Upload,
  Zap,
} from "lucide-react";
import { SAMPLE_SCHEDULE_CSV, parseExamScheduleCsv } from "@/lib/clinical/scheduleCsv";
import { CLINICAL_TEMPLATES, DEFAULT_VOICE_MACROS } from "@/lib/clinical/templates";
import type { ExamScheduleItem } from "@/lib/clinical/types";
import { clearWorklist, loadSavedWorklist, savePendingLaunch, saveWorklist } from "@/lib/clinical/worklistStore";
import type { MonitorSelectionMode } from "@/lib/transport/loopbackWs";

export default function RadiologistWorklistPage() {
  const router = useRouter();

  const [worklist, setWorklist] = useState<ExamScheduleItem[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [modalityFilter, setModalityFilter] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [warnings, setWarnings] = useState<string[]>([]);

  // Per-launch radiologist choices
  const [selectedTemplateId, setSelectedTemplateId] = useState<string>(CLINICAL_TEMPLATES[0].template_id);
  const [preselectedMacroIds, setPreselectedMacroIds] = useState<string[]>([]);
  const [monitorMode, setMonitorMode] = useState<MonitorSelectionMode>("both");
  const [autoApplySubTemplates, setAutoApplySubTemplates] = useState<boolean>(true);

  useEffect(() => {
    const saved = loadSavedWorklist();
    setWorklist(saved);
    if (saved.length > 0) setSelectedId(saved[0].schedule_id);
  }, []);

  const selectedExam = useMemo(
    () => worklist.find((e) => e.schedule_id === selectedId) ?? worklist[0] ?? null,
    [worklist, selectedId]
  );

  // Automatically sync Base Template whenever the radiologist selects a scheduled exam
  useEffect(() => {
    if (!selectedExam) return;
    const valid = CLINICAL_TEMPLATES.some((t) => t.template_id === selectedExam.template_id);
    setSelectedTemplateId(valid ? selectedExam.template_id : CLINICAL_TEMPLATES[0].template_id);
    setPreselectedMacroIds([]);
  }, [selectedExam]);

  const activeTemplate = useMemo(
    () => CLINICAL_TEMPLATES.find((t) => t.template_id === selectedTemplateId) ?? CLINICAL_TEMPLATES[0],
    [selectedTemplateId]
  );

  const matchingSubTemplates = useMemo(
    () =>
      DEFAULT_VOICE_MACROS.filter(
        (m) =>
          m.modalities.includes(activeTemplate.modality) ||
          (activeTemplate.modality === "CT_CAP" && m.modalities.includes("CT"))
      ),
    [activeTemplate.modality]
  );

  const filteredWorklist = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return worklist.filter((item) => {
      if (modalityFilter !== "ALL" && item.modality !== modalityFilter) return false;
      if (!q) return true;
      return (
        item.exam_name.toLowerCase().includes(q) ||
        item.accession_number.toLowerCase().includes(q) ||
        item.indication.toLowerCase().includes(q) ||
        item.patient_label.toLowerCase().includes(q)
      );
    });
  }, [worklist, modalityFilter, searchQuery]);

  const modalityCounts = useMemo(() => {
    const counts: Record<string, number> = { ALL: worklist.length };
    for (const item of worklist) {
      counts[item.modality] = (counts[item.modality] || 0) + 1;
    }
    return counts;
  }, [worklist]);

  const handleUploadCsv = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const { items, warnings: w } = parseExamScheduleCsv(await file.text());
    setWarnings(w);
    if (items.length > 0) {
      setWorklist(items);
      saveWorklist(items);
      setSelectedId(items[0].schedule_id);
      setModalityFilter("ALL");
    }
    e.target.value = "";
  };

  const handleClearWorklist = () => {
    clearWorklist();
    setWorklist([]);
    setSelectedId("");
    setWarnings([]);
  };

  const handleDownloadCsvFormat = () => {
    const headerOnly = SAMPLE_SCHEDULE_CSV.split("\n")[0] + "\n";
    const blob = new Blob([headerOnly], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "radscribe_worklist_template.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const toggleMacro = (macroId: string) => {
    setPreselectedMacroIds((prev) =>
      prev.includes(macroId) ? prev.filter((id) => id !== macroId) : [...prev, macroId]
    );
  };

  const handleLaunchDictation = (examToLaunch?: ExamScheduleItem) => {
    const target = examToLaunch ?? selectedExam;
    const tplId = examToLaunch ? examToLaunch.template_id : selectedTemplateId;
    const safeSessionId = target
      ? target.accession_number.replace(/[^a-zA-Z0-9_-]/g, "_")
      : `session_${Date.now()}`;
    savePendingLaunch({
      sessionId: safeSessionId,
      exam: target ? { ...target, template_id: tplId } : null,
      templateId: tplId,
      preselectedMacroIds: examToLaunch ? [] : preselectedMacroIds,
      monitorMode,
      autoApplySubTemplates,
      createdAtMs: Date.now(),
    });
    router.push(`/session/${safeSessionId}`);
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-6 px-4 py-6 lg:px-6">
      {/* Clean Radiologist Worklist Header */}
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-800 pb-5">
        <div>
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-sky-400">
            <Stethoscope className="h-3.5 w-3.5" />
            Radiologist Reading Room
          </div>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-white">Exam Worklist</h1>
          <p className="mt-1 text-sm text-slate-400">
            Upload your scheduled exam CSV worklist to select a study, auto-match its base template, and launch dictation.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/help?video=radiologist#training-videos"
            className="inline-flex h-9 items-center gap-1.5 rounded-full border border-sky-500/40 bg-sky-500/10 px-3 text-xs font-semibold text-sky-300 transition hover:bg-sky-500/20"
          >
            <PlayCircle className="h-3.5 w-3.5" />
            Walkthrough Video
          </Link>
          <button
            type="button"
            onClick={handleDownloadCsvFormat}
            className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 text-xs font-medium text-slate-200 hover:bg-slate-800"
          >
            <Download className="h-3.5 w-3.5" />
            CSV Header Format
          </button>
          {worklist.length > 0 && (
            <button
              type="button"
              onClick={handleClearWorklist}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 text-xs font-medium text-slate-300 hover:border-rose-500/40 hover:text-rose-300"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Clear Worklist
            </button>
          )}
          <label className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-lg bg-sky-600 px-3.5 text-xs font-semibold text-white hover:bg-sky-500">
            <Upload className="h-3.5 w-3.5" />
            Upload Worklist CSV
            <input type="file" accept=".csv,text/csv" onChange={(e) => void handleUploadCsv(e)} className="sr-only" />
          </label>
        </div>
      </div>

      {warnings.length > 0 && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-950/25 px-4 py-2.5 text-xs text-amber-200">
          {warnings[0]}
        </div>
      )}

      {/* Filter & Search Bar (only shown when worklist has studies) */}
      {worklist.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-1.5">
            {["ALL", "US", "CT_CAP", "CT", "MRI", "XR"].map((mod) => {
              const count = modalityCounts[mod] ?? 0;
              if (mod !== "ALL" && count === 0) return null;
              const active = modalityFilter === mod;
              return (
                <button
                  key={mod}
                  type="button"
                  onClick={() => setModalityFilter(mod)}
                  className={`rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                    active
                      ? "bg-sky-600 text-white"
                      : "border border-slate-800 bg-slate-900 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                  }`}
                >
                  {mod === "ALL" ? "All Studies" : mod} ({count})
                </button>
              );
            })}
          </div>

          <div className="relative w-full sm:w-72">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter accession, exam, indication..."
              className="h-9 w-full rounded-lg border border-slate-800 bg-slate-900 pl-9 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
            />
          </div>
        </div>
      )}

      {/* Main 2-Column Reading Room Layout */}
      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-12">
        {/* LEFT (7 cols): Uploaded Worklist or Clean Empty State */}
        <section className="space-y-2.5 lg:col-span-7">
          {worklist.length === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-800 bg-slate-900/40 px-6 py-16 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-sky-600/15 text-sky-400">
                <Upload className="h-6 w-6" />
              </div>
              <h2 className="mt-4 text-base font-semibold text-white">No scheduled exams uploaded</h2>
              <p className="mt-1.5 max-w-md text-xs leading-relaxed text-slate-400">
                Upload your reading-room CSV exam schedule to populate your worklist and automatically map each study to its base template, or launch an ad-hoc dictation session on the right.
              </p>
              <div className="mt-5 flex flex-wrap items-center justify-center gap-2.5">
                <label className="inline-flex h-10 cursor-pointer items-center gap-2 rounded-lg bg-sky-600 px-4 text-xs font-semibold text-white hover:bg-sky-500">
                  <Upload className="h-4 w-4" />
                  Upload Worklist CSV
                  <input type="file" accept=".csv,text/csv" onChange={(e) => void handleUploadCsv(e)} className="sr-only" />
                </label>
                <button
                  type="button"
                  onClick={handleDownloadCsvFormat}
                  className="inline-flex h-10 items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-4 text-xs font-medium text-slate-200 hover:bg-slate-800"
                >
                  <Download className="h-4 w-4" />
                  Download CSV Header Format
                </button>
              </div>
            </div>
          ) : filteredWorklist.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-800 p-10 text-center text-sm text-slate-500">
              No scheduled exams match your search filter.
            </div>
          ) : (
            filteredWorklist.map((exam) => {
              const isSelected = selectedExam?.schedule_id === exam.schedule_id;
              const matchedTpl =
                CLINICAL_TEMPLATES.find((t) => t.template_id === exam.template_id) ?? CLINICAL_TEMPLATES[0];
              return (
                <div
                  key={exam.schedule_id}
                  onClick={() => setSelectedId(exam.schedule_id)}
                  onDoubleClick={() => handleLaunchDictation(exam)}
                  className={`group cursor-pointer rounded-xl border p-4 transition ${
                    isSelected
                      ? "border-sky-500 bg-sky-500/10 shadow-lg shadow-sky-950/30"
                      : "border-slate-800 bg-slate-900/50 hover:border-slate-700 hover:bg-slate-900"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] font-bold text-sky-300">
                        {exam.modality}
                      </span>
                      <span className="font-mono text-xs text-slate-400 tabular-nums">{exam.scheduled_time}</span>
                      <span className="text-slate-700">·</span>
                      <span className="font-mono text-xs font-medium text-slate-300">{exam.accession_number}</span>
                      <span className="text-slate-700">·</span>
                      <span className="text-xs text-slate-300">
                        {exam.patient_sex} · {exam.patient_age}y
                      </span>
                    </div>
                    {exam.prior_date && (
                      <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
                        <Calendar className="h-3 w-3" />
                        Prior {exam.prior_date}
                      </span>
                    )}
                  </div>

                  <div className="mt-2 flex items-start justify-between gap-4">
                    <div className="min-w-0">
                      <h2 className="text-base font-semibold text-white">{exam.exam_name}</h2>
                      <p className="mt-0.5 text-xs text-slate-400">{exam.indication}</p>
                    </div>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleLaunchDictation(exam);
                      }}
                      className="shrink-0 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-100 opacity-90 transition hover:border-sky-500 hover:bg-sky-600 hover:text-white group-hover:opacity-100"
                    >
                      Open →
                    </button>
                  </div>

                  <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-800/80 pt-2.5 text-[11px] text-slate-400">
                    <FileText className="h-3.5 w-3.5 text-sky-400" />
                    <span>Base Template:</span>
                    <span className="font-medium text-slate-200">{matchedTpl.name}</span>
                  </div>
                </div>
              );
            })
          )}
        </section>

        {/* RIGHT (5 cols): Study / Template Launch & Sub-Template Selector */}
        <aside className="sticky top-20 rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-5">
          <div className="space-y-5">
            {/* Selected Exam Summary or Ad-Hoc Header */}
            <div className="border-b border-slate-800 pb-4">
              {selectedExam ? (
                <>
                  <div className="flex items-center justify-between font-mono text-xs text-sky-400">
                    <span>{selectedExam.accession_number}</span>
                    <span>
                      {selectedExam.modality} · {selectedExam.patient_sex} {selectedExam.patient_age}y
                    </span>
                  </div>
                  <h2 className="mt-1 text-lg font-bold text-white">{selectedExam.exam_name}</h2>
                  <p className="mt-1 text-xs leading-relaxed text-slate-400">{selectedExam.indication}</p>
                  {selectedExam.prior_summary && (
                    <div className="mt-2.5 rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-300">
                      <span className="font-semibold text-emerald-400">Prior ({selectedExam.prior_date}):</span>{" "}
                      {selectedExam.prior_summary}
                    </div>
                  )}
                </>
              ) : (
                <>
                  <div className="font-mono text-xs text-sky-400">AD-HOC SESSION</div>
                  <h2 className="mt-1 text-lg font-bold text-white">Direct Dictation Launch</h2>
                  <p className="mt-1 text-xs leading-relaxed text-slate-400">
                    Choose a base template and optional sub-templates below to begin dictating immediately without a worklist CSV.
                  </p>
                </>
              )}
            </div>

            {/* 1. Base Template Selector */}
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label htmlFor="launch-base-template" className="text-xs font-semibold text-white">
                  Base Template
                </label>
                {selectedExam && (
                  <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
                    Auto-matched to exam
                  </span>
                )}
              </div>
              <select
                id="launch-base-template"
                value={selectedTemplateId}
                onChange={(e) => setSelectedTemplateId(e.target.value)}
                className="h-10 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs font-medium text-white focus:border-sky-500 focus:outline-none"
              >
                {CLINICAL_TEMPLATES.map((t) => (
                  <option key={t.template_id} value={t.template_id}>
                    {t.name} ({t.modality})
                  </option>
                ))}
              </select>
              <p className="text-[11px] text-slate-500">
                {activeTemplate.fields.length - 1} anatomical sections + structured Impression.
              </p>
            </div>

            {/* 2. Sub-Templates & Macros */}
            <div className="space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h3 className="text-xs font-semibold text-white">Sub-Templates &amp; Macros</h3>
                  <p className="text-[11px] text-slate-400">
                    Click to pre-apply, or speak naturally to auto-select during dictation.
                  </p>
                </div>
                <label className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-full border border-slate-700 bg-slate-950 px-2.5 py-1 text-[11px] text-slate-300">
                  <input
                    type="checkbox"
                    checked={autoApplySubTemplates}
                    onChange={(e) => setAutoApplySubTemplates(e.target.checked)}
                    className="accent-sky-500"
                  />
                  <Sparkles className="h-3 w-3 text-sky-400" />
                  Auto-detect
                </label>
              </div>

              <div className="grid max-h-48 grid-cols-1 gap-1.5 overflow-y-auto pr-0.5 sm:grid-cols-2">
                {matchingSubTemplates.map((macro) => {
                  const checked = preselectedMacroIds.includes(macro.macro_id);
                  return (
                    <button
                      key={macro.macro_id}
                      type="button"
                      onClick={() => toggleMacro(macro.macro_id)}
                      className={`flex items-start justify-between gap-2 rounded-lg border p-2.5 text-left transition ${
                        checked
                          ? "border-sky-500 bg-sky-500/15 text-white"
                          : "border-slate-800 bg-slate-950 text-slate-300 hover:border-slate-700"
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="truncate text-xs font-semibold">{macro.label}</div>
                        <div className="mt-0.5 inline-flex items-center gap-1 font-mono text-[10px] text-slate-400">
                          <Zap className="h-2.5 w-2.5 text-sky-400" />
                          &quot;{macro.trigger_phrase}&quot;
                        </div>
                      </div>
                      {checked && <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-sky-400" />}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* 3. Diagnostic Display Capture Mode */}
            <div className="space-y-2">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-white">
                <Monitor className="h-3.5 w-3.5 text-sky-400" />
                Diagnostic Display Capture
              </div>
              <div className="grid grid-cols-3 gap-1 rounded-lg border border-slate-800 bg-slate-950 p-1 text-xs">
                {(
                  [
                    { id: "monitor_1", label: "Monitor 1" },
                    { id: "monitor_2", label: "Monitor 2" },
                    { id: "both", label: "Both Monitors" },
                  ] as const
                ).map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setMonitorMode(opt.id)}
                    className={`rounded-md py-1.5 font-semibold transition ${
                      monitorMode === opt.id ? "bg-sky-600 text-white" : "text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Primary Launch CTA */}
            <button
              type="button"
              onClick={() => handleLaunchDictation()}
              className="inline-flex h-11 w-full items-center justify-center gap-2 rounded-lg bg-sky-600 text-sm font-semibold text-white transition hover:bg-sky-500"
            >
              <span>{selectedExam ? "Start Dictation" : "Start Blank Dictation"}</span>
              <ArrowRight className="h-4 w-4" />
            </button>
          </div>
        </aside>
      </div>
    </div>
  );
}
