"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Calendar, CheckCircle2, RefreshCw, RotateCcw, ShieldCheck, Sparkles, Users, XCircle } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { ReportDiffRecord, RuleProposal } from "@/lib/clinical/types";

export default function AdminLearningReviewPage() {
  const [proposals, setProposals] = useState<RuleProposal[]>([]);
  const [diffs, setDiffs] = useState<ReportDiffRecord[]>([]);
  const [busyCadence, setBusyCadence] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string>("");

  const loadData = useCallback(async () => {
    try {
      const [propsRes, diffsRes] = await Promise.all([
        apiFetch<RuleProposal[]>("/api/v1/learning/proposals?limit=100"),
        apiFetch<ReportDiffRecord[]>("/api/v1/learning/diffs?limit=50"),
      ]);
      setProposals(propsRes);
      setDiffs(diffsRes);
    } catch {
      // Offline safe
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleRunReview = async (cadence: "weekly" | "monthly" | "quarterly") => {
    setBusyCadence(cadence);
    setStatusMsg("");
    try {
      const res = await apiFetch<{ cadence: string; created: RuleProposal[] }>(`/api/v1/learning/review/${cadence}`, {
        method: "POST",
      });
      setStatusMsg(
        `${cadence.toUpperCase()} review complete: ${res.created.length} new rule proposal(s) queued for clinician/admin approval.`
      );
      await loadData();
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Cadence review failed");
    } finally {
      setBusyCadence(null);
    }
  };

  const handleAction = async (proposalId: string, action: "approve" | "dismiss" | "rollback") => {
    await apiFetch(`/api/v1/learning/proposals/${proposalId}/${action}`, { method: "POST" });
    setStatusMsg(
      action === "approve"
        ? "Rule approved & hard-coded into deterministic StyleProfile (<1ms, $0.00 AI cost)."
        : action === "rollback"
          ? "Hard-coded rule rolled back and logged to immutable audit trail."
          : "Proposal dismissed."
    );
    await loadData();
  };

  const pending = proposals.filter((p) => p.status === "pending_review");
  const resolved = proposals.filter((p) => p.status !== "pending_review");

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <h1 className="text-xl font-bold text-white">Cadence Report-Diff Learning &amp; Hard-Coded Rule Queue</h1>
          <p className="mt-1 text-xs text-slate-400">
            Automated Weekly (per-radiologist), Monthly (cross-user practice template), and Quarterly (hygiene) reviews of
            de-identified sign-off diffs. Nothing mutates silently—every hard-coded rule requires explicit approval and supports 1-click rollback.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(["weekly", "monthly", "quarterly"] as const).map((cad) => (
            <button
              key={cad}
              type="button"
              disabled={busyCadence !== null}
              onClick={() => void handleRunReview(cad)}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-600/20 px-3 text-xs font-semibold capitalize text-sky-200 transition hover:bg-sky-600/35 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${busyCadence === cad ? "animate-spin" : ""}`} />
              Run {cad} Review
            </button>
          ))}
        </div>
      </div>

      {statusMsg && (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-500/40 bg-emerald-950/30 px-3.5 py-2.5 text-xs text-emerald-200">
          <ShieldCheck className="h-4 w-4 text-emerald-400" />
          {statusMsg}
        </div>
      )}

      {/* Summary KPIs */}
      <div className="grid gap-4 md:grid-cols-3">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>De-ID Sign-Off Diffs Captured</span>
            <Calendar className="h-4 w-4 text-sky-400" />
          </div>
          <div className="mt-2 font-mono text-2xl font-bold text-white">{diffs.length}</div>
          <div className="mt-1 text-[11px] text-slate-500">Append-only Firestore provenance</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Pending Rule Proposals</span>
            <Sparkles className="h-4 w-4 text-amber-400" />
          </div>
          <div className="mt-2 font-mono text-2xl font-bold text-amber-300">{pending.length}</div>
          <div className="mt-1 text-[11px] text-slate-500">Awaiting clinician / lead radiologist approval</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Hard-Coded Active Rules</span>
            <Users className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 font-mono text-2xl font-bold text-emerald-300">
            {resolved.filter((p) => p.status === "approved").length}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">Deterministic &lt;1ms runtime · $0.00 AI cost</div>
        </div>
      </div>

      {/* Pending Proposals Queue */}
      <section className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-5">
        <h2 className="text-sm font-bold text-white">Pending Review Queue ({pending.length})</h2>
        {pending.length === 0 ? (
          <p className="rounded-lg border border-dashed border-slate-800 py-8 text-center text-xs text-slate-500">
            No pending proposals yet. Copy/sign reports in the Dictation Workspace and run a Weekly, Monthly, or Quarterly review above.
          </p>
        ) : (
          <div className="space-y-3">
            {pending.map((p) => (
              <div key={p.proposal_id} className="space-y-2.5 rounded-lg border border-slate-800 bg-slate-950 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-full bg-sky-600/20 px-2.5 py-0.5 font-mono text-[10px] font-bold uppercase text-sky-300">
                      {p.cadence}
                    </span>
                    <span className="rounded-full border border-slate-700 px-2 py-0.5 font-mono text-[10px] uppercase text-slate-300">
                      {p.scope === "practice" ? "All Users (Practice)" : `User: ${p.radiologist_id}`}
                    </span>
                    <span className="text-xs font-semibold text-white">{p.title}</span>
                  </div>
                  <span className="font-mono text-[11px] text-emerald-300">
                    {p.occurrence_count}× · {p.consistency_pct}% consistency
                  </span>
                </div>

                <div className="grid gap-2 text-xs md:grid-cols-2">
                  <div className="rounded border border-rose-500/30 bg-rose-950/20 p-2.5">
                    <div className="mb-1 font-mono text-[10px] uppercase text-rose-300">Before (Default / Draft)</div>
                    <p className="text-slate-300">{p.before_example}</p>
                  </div>
                  <div className="rounded border border-emerald-500/30 bg-emerald-950/20 p-2.5">
                    <div className="mb-1 font-mono text-[10px] uppercase text-emerald-300">After (Consistent Radiologist Edit)</div>
                    <p className="text-white">{p.after_example}</p>
                  </div>
                </div>

                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => void handleAction(p.proposal_id, "dismiss")}
                    className="inline-flex h-8 items-center gap-1 rounded border border-slate-700 px-3 text-xs text-slate-300 hover:bg-slate-800"
                  >
                    <XCircle className="h-3.5 w-3.5" />
                    Dismiss
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleAction(p.proposal_id, "approve")}
                    className="inline-flex h-8 items-center gap-1.5 rounded bg-emerald-600 px-3 text-xs font-semibold text-white hover:bg-emerald-500"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    {p.scope === "practice" ? "Promote Across All Users" : "Approve & Hard-Code for User"}
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Resolved / Active Hard-Coded Rules with 1-Click Rollback */}
      {resolved.length > 0 && (
        <section className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <h2 className="text-sm font-bold text-white">Resolved &amp; Active Hard-Coded Rules ({resolved.length})</h2>
          <div className="space-y-2">
            {resolved.map((p) => (
              <div key={p.proposal_id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950 px-3.5 py-2.5 text-xs">
                <div className="space-y-0.5">
                  <div className="flex items-center gap-2">
                    <span
                      className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-bold uppercase ${
                        p.status === "approved"
                          ? "bg-emerald-500/20 text-emerald-300"
                          : p.status === "rolled_back"
                            ? "bg-amber-500/20 text-amber-300"
                            : "bg-slate-800 text-slate-400"
                      }`}
                    >
                      {p.status}
                    </span>
                    <span className="font-semibold text-white">{p.title}</span>
                  </div>
                  <p className="text-[11px] text-slate-400">
                    &ldquo;{p.before_example.slice(0, 60)}&rdquo; → &ldquo;{p.after_example.slice(0, 60)}&rdquo;
                  </p>
                </div>
                {p.status === "approved" && (
                  <button
                    type="button"
                    onClick={() => void handleAction(p.proposal_id, "rollback")}
                    className="inline-flex h-7 items-center gap-1 rounded border border-amber-500/40 px-2.5 text-[11px] font-semibold text-amber-300 hover:bg-amber-500/15"
                  >
                    <RotateCcw className="h-3 w-3" />
                    Rollback
                  </button>
                )}
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
