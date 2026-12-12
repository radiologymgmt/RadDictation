import Link from "next/link";
import { Activity, ShieldCheck, Stethoscope, Sliders, Database, FileText, Cpu, ScrollText, HelpCircle } from "lucide-react";

export default function HomePage() {
  const cards = [
    {
      href: "/session/demo_session_01",
      title: "Radiologist Dictation Workspace",
      desc: "Split-pane TipTap CT CAP editor, <150ms local loopback caliper sidecar, verified longitudinal prior linking, and Non-SaMD QA badges.",
      icon: Stethoscope,
      badge: "Clinical Workspace",
    },
    {
      href: "/dashboard",
      title: "Admin Dashboard & AI Kill-Switch",
      desc: "Fail-closed Global AI toggle, UTC auto-shutoff timer, live Gemini & STT V2 spend telemetry, and system health.",
      icon: Activity,
      badge: "Zero-Cost Guard",
    },
    {
      href: "/datasets",
      title: "Prior Dataset Uploader & De-ID",
      desc: "Client-side DICOM PS3.15 pre-upload scrubbing, pixel banner redaction preview, Extraction Verification Inspector, and Demo Case Presets.",
      icon: Database,
      badge: "HIPAA Pre-Upload De-ID",
    },
    {
      href: "/templates",
      title: "CT CAP Templates & Macros",
      desc: "10-section CT CAP structured report builder, deterministic placeholder tags, and normal-organ voice/hotkey macros.",
      icon: FileText,
      badge: "CT CAP Default",
    },
    {
      href: "/modalities",
      title: "Modality Registry & HUD Calibration",
      desc: "Pluggable modality schemas (CT_CAP, MRI, Ultrasound) and interactive normalized (0.0-1.0) 2x2 PACS HUD Calibration Studio.",
      icon: Cpu,
      badge: "DPI-Aware 2x2",
    },
    {
      href: "/users",
      title: "Users, RBAC & Workstation Pairing",
      desc: "Manage roles, radiologist rounding/citation preferences, 5-minute single-use pairing codes, and device revocation.",
      icon: Sliders,
      badge: "RBAC + Devices",
    },
    {
      href: "/audit",
      title: "Immutable Audit Log & QA Rules",
      desc: "Append-only provenance trail and deterministic transcription QA thresholds (numeric tolerance, centroid laterality).",
      icon: ScrollText,
      badge: "Append-Only",
    },
    {
      href: "/help",
      title: "Help Guide & Suggestions",
      desc: "Step-by-step guides for daily dictation, building templates & macros, uploading de-identified prior studies, and submitting product suggestions.",
      icon: HelpCircle,
      badge: "Guide + Feedback",
    },
  ];

  return (
    <div className="mx-auto max-w-6xl space-y-8 p-6">
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full border border-emerald-500/40 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
              <ShieldCheck className="h-3.5 w-3.5" />
              Strictly Non-SaMD Passive Scribe &amp; Administrative Indexer
            </div>
            <h1 className="mt-3 text-2xl font-bold tracking-tight text-white">
              RadScribe Platform
            </h1>
            <p className="mt-1 max-w-2xl text-sm text-slate-400">
              Unified Next.js clinical documentation and admin control console. Local 2×2 PACS
              marking capture runs over loopback WebSocket (&lt;150ms) at $0.00 cloud AI cost in
              Standby Mode.
            </p>
          </div>
          <Link
            href="/session/demo_session_01"
            className="rounded-lg bg-sky-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-sky-500"
          >
            Launch CT CAP Case 01 →
          </Link>
        </div>
      </section>

      <section className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <Link
              key={c.href}
              href={c.href}
              className="group rounded-xl border border-slate-800 bg-slate-900/50 p-5 transition hover:border-sky-500/50 hover:bg-slate-900"
            >
              <div className="flex items-center justify-between">
                <Icon className="h-5 w-5 text-sky-400" />
                <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] font-medium text-slate-300">
                  {c.badge}
                </span>
              </div>
              <h2 className="mt-3 text-base font-semibold text-white group-hover:text-sky-300">
                {c.title}
              </h2>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-400">{c.desc}</p>
            </Link>
          );
        })}
      </section>
    </div>
  );
}
