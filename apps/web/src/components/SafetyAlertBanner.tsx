"use client";

import React, { useState } from "react";
import { AlertTriangle, ArrowLeftRight, CheckCircle2, PhoneCall, ShieldAlert } from "lucide-react";
import type { CriticalCommunicationLog, SafetyFlag } from "@/lib/clinical/types";

interface SafetyAlertBannerProps {
  flags: SafetyFlag[];
  onResolve: (flagId: string, action: "confirm" | "swap_side" | "dismiss") => void;
  onLogCriticalComm: (communicatedTo: string, method: CriticalCommunicationLog["method"]) => void;
}

export function SafetyAlertBanner({ flags, onResolve, onLogCriticalComm }: SafetyAlertBannerProps) {
  const [clinicianName, setClinicianName] = useState("Dr. Elena Vance");
  const [commMethod, setCommMethod] = useState<CriticalCommunicationLog["method"]>("Phone");

  const unresolved = flags.filter((f) => !f.resolved);
  if (unresolved.length === 0) return null;

  return (
    <div className="space-y-2" role="region" aria-label="Clinical safety alerts">
      {unresolved.map((flag) => {
        const isCritical = flag.severity === "critical";
        const isAcrCritical = flag.code === "ACR_CRITICAL_FINDING";

        return (
          <div
            key={flag.flag_id}
            className={`rounded-lg border p-3 space-y-2.5 ${
              isCritical
                ? "border-rose-500/45 bg-rose-950/35 text-rose-100"
                : "border-amber-500/45 bg-amber-950/30 text-amber-100"
            }`}
          >
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
              <div className="flex items-start gap-2">
                {isCritical ? (
                  <ShieldAlert className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
                ) : (
                  <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                )}
                <div className="text-xs leading-relaxed">
                  <div className="font-semibold">
                    {flag.code === "LATERALITY_CONFLICT"
                      ? "Laterality Conflict Detected"
                      : flag.code === "MEASUREMENT_UNGROUNDED"
                        ? "Measurement Grounding Verification Required"
                        : isAcrCritical
                          ? "ACR Critical Finding — Closed-Loop Communication Required"
                          : "Clinical Plausibility Alert"}
                  </div>
                  <p className="opacity-90 mt-0.5">{flag.message}</p>
                </div>
              </div>

              {!isAcrCritical && (
                <div className="flex items-center gap-2 shrink-0">
                  {flag.code === "LATERALITY_CONFLICT" && flag.spoken_laterality && (
                    <button
                      type="button"
                      onClick={() => onResolve(flag.flag_id, "swap_side")}
                      className="px-2.5 py-1.5 rounded border border-amber-500/40 bg-slate-900 text-xs font-medium inline-flex items-center gap-1.5 hover:bg-slate-800 whitespace-nowrap"
                    >
                      <ArrowLeftRight className="w-3 h-3" />
                      <span>Swap to {flag.spoken_laterality}</span>
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => onResolve(flag.flag_id, "confirm")}
                    className="px-2.5 py-1.5 rounded bg-slate-100 text-slate-900 text-xs font-semibold inline-flex items-center gap-1.5 hover:opacity-90 whitespace-nowrap"
                  >
                    <CheckCircle2 className="w-3 h-3" />
                    <span>Confirm</span>
                  </button>
                </div>
              )}
            </div>

            {isAcrCritical && (
              <div className="pt-2 border-t border-rose-500/25 flex flex-wrap items-center gap-2">
                <label className="text-[11px] font-medium opacity-90">Communicated to:</label>
                <input
                  type="text"
                  aria-label="Ordering clinician name"
                  value={clinicianName}
                  onChange={(e) => setClinicianName(e.target.value)}
                  placeholder="Ordering physician"
                  className="h-8 px-2.5 rounded border border-rose-500/35 bg-slate-950 text-xs text-slate-100 min-w-[150px] flex-1"
                />
                <select
                  aria-label="Communication method"
                  value={commMethod}
                  onChange={(e) => setCommMethod(e.target.value as CriticalCommunicationLog["method"])}
                  className="h-8 px-2 rounded border border-rose-500/35 bg-slate-950 text-xs text-slate-100"
                >
                  <option value="Phone">Phone</option>
                  <option value="Secure Chat">Secure Chat</option>
                  <option value="In Person">In Person</option>
                </select>
                <button
                  type="button"
                  onClick={() => onLogCriticalComm(clinicianName.trim() || "Ordering Physician", commMethod)}
                  className="h-8 px-3 rounded bg-rose-600 hover:bg-rose-500 text-white text-xs font-semibold inline-flex items-center gap-1.5 whitespace-nowrap"
                >
                  <PhoneCall className="w-3.5 h-3.5" />
                  <span>Log Communication</span>
                </button>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
