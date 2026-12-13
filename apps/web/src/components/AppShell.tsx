"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  Cpu,
  Database,
  FileCode2,
  FileText,
  HelpCircle,
  Power,
  ScrollText,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  Sparkles,
  Stethoscope,
} from "lucide-react";
import { apiFetch, type RuntimeFlagsEnvelope, type SpendTelemetry } from "@/lib/api";

interface RuntimeContextValue {
  flagsEnv: RuntimeFlagsEnvelope | null;
  spend: SpendTelemetry | null;
  refreshFlags: () => Promise<void>;
  toggleAI: (enabled: boolean, shutoffMinutes?: number) => Promise<void>;
  toggleCdsAssist: (enabled: boolean) => Promise<void>;
}

const RuntimeContext = createContext<RuntimeContextValue>({
  flagsEnv: null,
  spend: null,
  refreshFlags: async () => {},
  toggleAI: async () => {},
  toggleCdsAssist: async () => {},
});

export function useRuntimeFlags() {
  return useContext(RuntimeContext);
}

function formatCountdown(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [flagsEnv, setFlagsEnv] = useState<RuntimeFlagsEnvelope | null>(null);
  const [spend, setSpend] = useState<SpendTelemetry | null>(null);
  const [busy, setBusy] = useState(false);
  const [countdown, setCountdown] = useState(0);

  const refreshFlags = useCallback(async () => {
    try {
      const [rf, sp] = await Promise.all([
        apiFetch<RuntimeFlagsEnvelope>("/api/v1/runtime-flags"),
        apiFetch<SpendTelemetry>("/api/v1/telemetry/spend"),
      ]);
      setFlagsEnv(rf);
      setSpend(sp);
      setCountdown(rf.remaining_seconds);
    } catch {
      // Orchestrator offline -> fail-closed UI display
      setFlagsEnv({
        flags: {
          ai_enabled: false,
          ai_enabled_until: null,
          auto_shutoff_minutes: 60,
          cds_assist_enabled: false,
          active_modality: "CT_CAP",
          updated_by: "offline_fail_closed",
          updated_at: null,
        },
        effective_enabled: false,
        reason: "ORCHESTRATOR_OFFLINE_FAIL_CLOSED",
        remaining_seconds: 0,
      });
      setCountdown(0);
    }
  }, []);

  useEffect(() => {
    refreshFlags();
    const poll = setInterval(refreshFlags, 10000);
    return () => clearInterval(poll);
  }, [refreshFlags]);

  useEffect(() => {
    const tick = setInterval(() => {
      setCountdown((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(tick);
  }, []);

  const toggleAI = useCallback(
    async (enabled: boolean, shutoffMinutes?: number) => {
      setBusy(true);
      try {
        const res = await apiFetch<RuntimeFlagsEnvelope>("/api/v1/runtime-flags", {
          method: "PUT",
          body: JSON.stringify({
            ai_enabled: enabled,
            auto_shutoff_minutes: shutoffMinutes ?? flagsEnv?.flags.auto_shutoff_minutes ?? 60,
            cds_assist_enabled: flagsEnv?.flags.cds_assist_enabled ?? false,
          }),
        });
        setFlagsEnv(res);
        setCountdown(res.remaining_seconds);
      } finally {
        setBusy(false);
      }
    },
    [flagsEnv]
  );

  const toggleCdsAssist = useCallback(
    async (enabled: boolean) => {
      setBusy(true);
      try {
        const res = await apiFetch<RuntimeFlagsEnvelope>("/api/v1/runtime-flags", {
          method: "PUT",
          body: JSON.stringify({
            ai_enabled: Boolean(flagsEnv?.flags.ai_enabled),
            auto_shutoff_minutes: flagsEnv?.flags.auto_shutoff_minutes ?? 60,
            cds_assist_enabled: enabled,
          }),
        });
        setFlagsEnv(res);
        setCountdown(res.remaining_seconds);
      } finally {
        setBusy(false);
      }
    },
    [flagsEnv]
  );

  const aiOn = Boolean(flagsEnv?.effective_enabled && countdown > 0);
  const cdsOn = Boolean(flagsEnv?.flags.cds_assist_enabled);
  const navItems = [
    { href: "/session/demo_session_01", label: "Dictation", icon: Stethoscope },
    { href: "/profiler", label: "Style Profiler", icon: Sparkles },
    { href: "/interop", label: "HL7 / FHIR", icon: FileCode2 },
    { href: "/dashboard", label: "Dashboard", icon: Activity },
    { href: "/datasets", label: "Datasets", icon: Database },
    { href: "/templates", label: "Templates", icon: FileText },
    { href: "/modalities", label: "Modalities & HUD", icon: Cpu },
    { href: "/users", label: "Users & Pairing", icon: Sliders },
    { href: "/audit", label: "Audit & QA", icon: ScrollText },
    { href: "/help", label: "Help", icon: HelpCircle },
  ];

  return (
    <RuntimeContext.Provider value={{ flagsEnv, spend, refreshFlags, toggleAI, toggleCdsAssist }}>
      <div className="flex min-h-screen flex-col">
        <header className="sticky top-0 z-40 border-b border-slate-800 bg-slate-950/95 backdrop-blur">
          <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-3 px-4 py-2.5">
            <div className="flex items-center gap-5">
              <Link href="/" className="flex items-center gap-2 font-bold tracking-tight text-white">
                <span className="flex h-7 w-7 items-center justify-center rounded-md bg-sky-600 text-xs font-black">
                  RS
                </span>
                <span>RadScribe</span>
                <span className="hidden rounded border border-slate-700 px-1.5 py-0.5 text-[10px] font-medium text-slate-400 sm:inline">
                  Non-SaMD
                </span>
              </Link>
              <nav className="flex flex-wrap items-center gap-1">
                {navItems.map((item) => {
                  const Icon = item.icon;
                  const active = pathname === item.href || pathname.startsWith(item.href + "/");
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition ${
                        active
                          ? "bg-sky-600/20 text-sky-300 border border-sky-500/40"
                          : "text-slate-400 hover:bg-slate-800/80 hover:text-slate-200"
                      }`}
                    >
                      <Icon className="h-3.5 w-3.5" />
                      {item.label}
                    </Link>
                  );
                })}
              </nav>
            </div>

            {/* Persistent Global AI Kill-Switch Bar */}
            <div className="flex items-center gap-3">
              <div
                className={`flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium ${
                  aiOn
                    ? "border-emerald-500/50 bg-emerald-500/15 text-emerald-300"
                    : "border-slate-700 bg-slate-900 text-slate-300"
                }`}
              >
                {aiOn ? (
                  <>
                    <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
                    <span>AI Assist: ON — expires in {formatCountdown(countdown)}</span>
                  </>
                ) : (
                  <>
                    <ShieldAlert className="h-3.5 w-3.5 text-amber-400" />
                    <span>AI Assist: OFF (Standby — $0.00 Cloud AI)</span>
                  </>
                )}
              </div>

              {spend && (
                <span className="hidden rounded bg-slate-900 px-2.5 py-1 font-mono text-[11px] text-slate-400 xl:inline">
                  Spend: ${spend.estimated_total_usd.toFixed(4)}
                </span>
              )}

              <button
                type="button"
                disabled={busy}
                onClick={() => toggleCdsAssist(!cdsOn)}
                title="Toggle clinician-reviewed CDS Assist helpers (AI Impression Draft, ACR/Fleischner Cards, Critical Triage)"
                className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs font-medium transition ${
                  cdsOn
                    ? "border-sky-500/50 bg-sky-500/20 text-sky-200 hover:bg-sky-500/30"
                    : "border-slate-700 bg-slate-900 text-slate-400 hover:text-slate-200"
                } disabled:opacity-50`}
              >
                <Sparkles className="h-3.5 w-3.5" />
                {cdsOn ? "CDS Assist: ON" : "CDS Assist: OFF"}
              </button>

              <button
                type="button"
                disabled={busy}
                onClick={() => toggleAI(!aiOn)}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                  aiOn
                    ? "bg-rose-600 text-white hover:bg-rose-500"
                    : "bg-emerald-600 text-white hover:bg-emerald-500"
                } disabled:opacity-50`}
              >
                <Power className="h-3.5 w-3.5" />
                {aiOn ? "Kill AI Now" : "Enable Live AI"}
              </button>
            </div>
          </div>
        </header>

        <main className="flex-1">{children}</main>
      </div>
    </RuntimeContext.Provider>
  );
}
