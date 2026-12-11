"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { CalibrationStudio } from "@/components/CalibrationStudio";

interface ModalityItem {
  modality_id: string;
  display_name: string;
  description: string;
  supported_layouts: string[];
  default_template_id: string;
  enabled: boolean;
}

export default function AdminModalitiesPage() {
  const [modalities, setModalities] = useState<ModalityItem[]>([]);

  useEffect(() => {
    apiFetch<ModalityItem[]>("/api/v1/modalities")
      .then(setModalities)
      .catch(() => {});
  }, []);

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div>
        <h1 className="text-xl font-bold text-white">Modality Registry &amp; Visual PACS HUD Calibration Studio</h1>
        <p className="text-xs text-slate-400">
          Pluggable Firestore modality schemas starting with CT_CAP, extensible to CT_NEURO, CTA, MRI, Ultrasound, and X-Ray.
        </p>
      </div>

      <div className="grid gap-3 md:grid-cols-3">
        {modalities.map((m) => (
          <div key={m.modality_id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-mono font-bold text-sky-300">{m.modality_id}</span>
              <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-[10px] text-emerald-300">
                {m.enabled ? "Active" : "Disabled"}
              </span>
            </div>
            <div className="mt-1.5 font-semibold text-white">{m.display_name}</div>
            <p className="mt-1 text-[11px] text-slate-400">{m.description}</p>
            <div className="mt-2 font-mono text-[10px] text-slate-500">
              Layouts: {m.supported_layouts.join(", ")}
            </div>
          </div>
        ))}
      </div>

      <CalibrationStudio />
    </div>
  );
}
