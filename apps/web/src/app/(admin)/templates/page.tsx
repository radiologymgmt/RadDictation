"use client";

import React, { useEffect, useState } from "react";
import { apiFetch, type ReportTemplateDto } from "@/lib/api";

export default function AdminTemplatesPage() {
  const [templates, setTemplates] = useState<ReportTemplateDto[]>([]);

  useEffect(() => {
    apiFetch<ReportTemplateDto[]>("/api/v1/templates")
      .then(setTemplates)
      .catch(() => {});
  }, []);

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div>
        <h1 className="text-xl font-bold text-white">Report Templates &amp; Voice Macros</h1>
        <p className="text-xs text-slate-400">
          Pre-populated with the 10-section CT CAP structured template and deterministic placeholder tags
          (<code>{"{{finding.<section_key>}}"}</code>, <code>{"{{citation.series_image}}"}</code>,{" "}
          <code>{"{{prior.delta_summary}}"}</code>).
        </p>
      </div>

      {templates.map((tpl) => (
        <div key={tpl.template_id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
            <div>
              <h2 className="text-base font-bold text-white">{tpl.name}</h2>
              <p className="font-mono text-[11px] text-slate-400">
                ID: {tpl.template_id} · Modality: {tpl.modality_id} · v{tpl.version}
              </p>
            </div>
            <span className="rounded bg-sky-500/15 px-2.5 py-1 text-xs font-semibold text-sky-300">
              {tpl.sections.length} Anatomical Sections
            </span>
          </div>

          <div className="grid gap-2 md:grid-cols-2">
            {tpl.sections.map((s) => (
              <div key={s.section_key} className="rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-white">{s.title}</span>
                  <code className="text-[10px] text-sky-400">{s.placeholder_tag}</code>
                </div>
                <p className="mt-1 text-[11px] text-slate-400">{s.default_normal_text}</p>
              </div>
            ))}
          </div>

          <div>
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-400">Configured Voice &amp; Hotkey Macros</h3>
            <div className="mt-2 flex flex-wrap gap-2">
              {tpl.macros.map((m) => (
                <div key={m.macro_id} className="rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-xs">
                  <span className="font-semibold text-emerald-300">&ldquo;{m.trigger_phrase}&rdquo;</span>
                  {m.hotkey && <span className="ml-2 rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px]">{m.hotkey}</span>}
                </div>
              ))}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
