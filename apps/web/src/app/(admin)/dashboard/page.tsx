"use client";

import React, { useState } from "react";
import { Activity, Clock, DollarSign, Power, ShieldCheck } from "lucide-react";
import { useRuntimeFlags } from "@/components/AppShell";

export default function AdminDashboardPage() {
  const { flagsEnv, spend, toggleAI } = useRuntimeFlags();
  const [shutoffMins, setShutoffMins] = useState<number>(flagsEnv?.flags.auto_shutoff_minutes || 60);

  const aiOn = Boolean(flagsEnv?.effective_enabled);

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div>
        <h1 className="text-xl font-bold text-white">Admin Dashboard &amp; Zero-Cost AI Kill-Switch</h1>
        <p className="text-xs text-slate-400">
          Stateless fail-closed enforcement: Vertex AI (gemini-2.5-flash) and Cloud STT V2 are blocked at
          the API gateway whenever AI is OFF or <code>ai_enabled_until</code> has expired.
        </p>
      </div>

      {/* Master Kill-Switch Card */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Global AI Integration Gate
            </div>
            <div className="text-2xl font-bold text-white">
              {aiOn ? "LIVE DEMO MODE — AI ENABLED" : "STANDBY MODE — $0.00 CLOUD AI COST"}
            </div>
            <div className="text-xs text-slate-400">
              Gate reason: <span className="font-mono text-sky-300">{flagsEnv?.reason || "loading"}</span>
              {flagsEnv?.flags.ai_enabled_until && (
                <> · Expires UTC: <span className="font-mono">{flagsEnv.flags.ai_enabled_until}</span></>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-2 text-xs text-slate-300">
              <Clock className="h-4 w-4 text-slate-400" />
              Auto-Shutoff:
              <select
                value={shutoffMins}
                onChange={(e) => setShutoffMins(Number(e.target.value))}
                className="rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-white"
              >
                <option value={30}>30 mins</option>
                <option value={60}>60 mins</option>
                <option value={120}>120 mins</option>
              </select>
            </label>

            <button
              type="button"
              onClick={() => toggleAI(!aiOn, shutoffMins)}
              className={`inline-flex items-center gap-2 rounded-lg px-4 py-2.5 text-xs font-bold text-white transition ${
                aiOn ? "bg-rose-600 hover:bg-rose-500" : "bg-emerald-600 hover:bg-emerald-500"
              }`}
            >
              <Power className="h-4 w-4" />
              {aiOn ? "Disable AI Immediately" : `Enable AI (${shutoffMins}m Auto-Shutoff)`}
            </button>
          </div>
        </div>
      </div>

      {/* Spend & Telemetry Grid */}
      <div className="grid gap-4 md:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Estimated Spend</span>
            <DollarSign className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 font-mono text-2xl font-bold text-white">
            ${(spend?.estimated_total_usd ?? 0).toFixed(4)}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">Cloud Run min_instances = 0</div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Gemini Tokens (In / Out)</span>
            <Activity className="h-4 w-4 text-sky-400" />
          </div>
          <div className="mt-2 font-mono text-xl font-bold text-white">
            {(spend?.gemini_input_tokens ?? 0).toLocaleString()} /{" "}
            {(spend?.gemini_output_tokens ?? 0).toLocaleString()}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">Flattened prior fallback only</div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>STT V2 Audio Minutes</span>
            <Clock className="h-4 w-4 text-amber-400" />
          </div>
          <div className="mt-2 font-mono text-2xl font-bold text-white">
            {(spend?.stt_audio_minutes ?? 0).toFixed(2)} min
          </div>
          <div className="mt-1 text-[11px] text-slate-500">Gated by AI Kill-Switch</div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Regulatory Posture</span>
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 text-lg font-bold text-emerald-300">Non-SaMD</div>
          <div className="mt-1 text-[11px] text-slate-500">Passive scribe · Zero CADe/CADx</div>
        </div>
      </div>
    </div>
  );
}
