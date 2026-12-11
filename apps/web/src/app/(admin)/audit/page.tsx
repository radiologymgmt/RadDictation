"use client";

import React, { useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

interface QAConfigDto {
  numeric_tolerance_mm: number;
  enforce_series_image_citation: boolean;
  enable_laterality_soft_check: boolean;
  enable_unreferenced_caliper_check: boolean;
  voice_window_lookback_sec: number;
  voice_window_lookahead_sec: number;
}

interface AuditEntry {
  entry_id: string;
  timestamp: string;
  actor_user_id: string;
  action: string;
  session_id?: string | null;
  ai_enabled_at_event: boolean;
  details: Record<string, unknown>;
}

export default function AdminAuditPage() {
  const [qaCfg, setQaCfg] = useState<QAConfigDto | null>(null);
  const [logs, setLogs] = useState<AuditEntry[]>([]);
  const [savedMsg, setSavedMsg] = useState("");

  const load = useCallback(async () => {
    try {
      const [cfg, entries] = await Promise.all([
        apiFetch<QAConfigDto>("/api/v1/qa/config"),
        apiFetch<AuditEntry[]>("/api/v1/audit-logs?limit=100"),
      ]);
      setQaCfg(cfg);
      setLogs(entries);
    } catch {
      // Offline safe
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleSaveQa = async () => {
    if (!qaCfg) return;
    await apiFetch("/api/v1/qa/config", { method: "PUT", body: JSON.stringify(qaCfg) });
    setSavedMsg("QA thresholds saved & recorded to immutable audit log.");
    await load();
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div>
        <h1 className="text-xl font-bold text-white">Immutable Provenance Audit Log &amp; Non-SaMD QA Configurator</h1>
        <p className="text-xs text-slate-400">
          Firestore Security Rules enforce append-only writes on <code>audit_logs</code> (updates and deletes are denied).
        </p>
      </div>

      {qaCfg && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3 text-xs">
          <h2 className="text-sm font-bold text-white">Deterministic Transcription QA Rules</h2>
          <div className="grid gap-3 md:grid-cols-3">
            <label className="space-y-1">
              <span className="text-slate-400">Numeric Mismatch Tolerance (mm)</span>
              <input
                type="number"
                step="0.1"
                value={qaCfg.numeric_tolerance_mm}
                onChange={(e) => setQaCfg({ ...qaCfg, numeric_tolerance_mm: Number(e.target.value) })}
                className="w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-white"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-400">Voice Window Lookback (sec)</span>
              <input
                type="number"
                value={qaCfg.voice_window_lookback_sec}
                onChange={(e) => setQaCfg({ ...qaCfg, voice_window_lookback_sec: Number(e.target.value) })}
                className="w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-white"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-400">Voice Window Lookahead (sec)</span>
              <input
                type="number"
                value={qaCfg.voice_window_lookahead_sec}
                onChange={(e) => setQaCfg({ ...qaCfg, voice_window_lookahead_sec: Number(e.target.value) })}
                className="w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-white"
              />
            </label>
          </div>
          <div className="flex flex-wrap gap-4 pt-1">
            <label className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={qaCfg.enforce_series_image_citation}
                onChange={(e) => setQaCfg({ ...qaCfg, enforce_series_image_citation: e.target.checked })}
              />
              Enforce (Series, Image) citations
            </label>
            <label className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={qaCfg.enable_laterality_soft_check}
                onChange={(e) => setQaCfg({ ...qaCfg, enable_laterality_soft_check: e.target.checked })}
              />
              Enable orientation-aware centroid laterality soft check
            </label>
            <label className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={qaCfg.enable_unreferenced_caliper_check}
                onChange={(e) => setQaCfg({ ...qaCfg, enable_unreferenced_caliper_check: e.target.checked })}
              />
              Warn on unreferenced CURRENT calipers at sign-off
            </label>
          </div>
          <div className="flex items-center gap-3 pt-2">
            <button
              type="button"
              onClick={handleSaveQa}
              className="rounded bg-sky-600 px-3 py-1.5 font-semibold text-white hover:bg-sky-500"
            >
              Save QA Configuration
            </button>
            {savedMsg && <span className="text-emerald-300">{savedMsg}</span>}
          </div>
        </div>
      )}

      <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/50">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-800 bg-slate-950 text-slate-400">
            <tr>
              <th className="px-4 py-2.5">Timestamp (UTC)</th>
              <th className="px-4 py-2.5">Actor</th>
              <th className="px-4 py-2.5">Action</th>
              <th className="px-4 py-2.5">AI Active</th>
              <th className="px-4 py-2.5">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800 font-mono text-[11px]">
            {logs.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                  No audit events recorded yet. Toggle AI or capture a marking to see provenance records.
                </td>
              </tr>
            ) : (
              logs.map((entry) => (
                <tr key={entry.entry_id}>
                  <td className="px-4 py-2.5 text-slate-400">{entry.timestamp}</td>
                  <td className="px-4 py-2.5 text-slate-200">{entry.actor_user_id}</td>
                  <td className="px-4 py-2.5 text-sky-300">{entry.action}</td>
                  <td className="px-4 py-2.5">
                    {entry.ai_enabled_at_event ? (
                      <span className="text-emerald-400">ON</span>
                    ) : (
                      <span className="text-slate-500">OFF</span>
                    )}
                  </td>
                  <td className="px-4 py-2.5 text-slate-400">{JSON.stringify(entry.details)}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
