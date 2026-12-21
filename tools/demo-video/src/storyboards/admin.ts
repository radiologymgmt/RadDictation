import type { StoryboardSpec } from "../types.js";

export const adminStoryboard: StoryboardSpec = {
  id: "admin",
  slug: "raddictation-admin-walkthrough",
  title: "Admin Console, Templates, Style Profiler & Interop Walkthrough",
  audience: "Radiology Administrators, PACS Managers & IT Operations",
  voice: "Charon",
  brandName: "RadDictation by RadManagement LLC",
  introEyebrow: "RadDictation by RadManagement LLC · Administrator Guide",
  introTitle: "Admin Console, Governance & Interoperability",
  introSubtitle:
    "Manage the zero-cost AI Kill-Switch, structured templates, client-side de-identified priors, offline Style Profiler, HL7v2/FHIR exports, and immutable audit logs.",
  closingTitle: "Enterprise Governance Built for Clinical Radiology",
  closingSubtitle:
    "RadDictation by RadManagement LLC — Fail-closed cost control, client-side PHI scrubbing, and append-only provenance auditing.",
  posterAtSec: 26,
  beats: [
    {
      id: "a01_admin_console_overview",
      stepBadge: "Step 1 · Admin Console",
      caption: "All configuration, dataset, template, and governance tools live in the dedicated Admin tab",
      narration:
        "Welcome to the RadDictation Administrator walkthrough by RadManagement LLC. To keep the reading room uncluttered for radiologists, every administrative workflow—AI cost governance, prior datasets, base templates, style profiling, HL7 and FHIR interoperability, device pairing, and audit logging—is separated inside the dedicated Admin Console.",
      tailPauseMs: 500,
      run: async (ctx) => {
        await ctx.page.goto(`${ctx.baseUrl}/`, { waitUntil: "networkidle" });
        await ctx.page.waitForSelector("a:has-text('Admin')", { timeout: 15_000 });
        await ctx.hideSlate();
        await ctx.pause(1100);
        await ctx.smoothClick("header a:has-text('Admin')");
        await ctx.page.waitForURL(/\/dashboard/, { timeout: 15_000 });
        await ctx.page.waitForSelector("text=Admin Dashboard", { timeout: 15_000 });
        await ctx.waitForRemainingBeat();
      },
    },
    {
      id: "a02_ai_kill_switch",
      stepBadge: "Step 2 · AI Kill-Switch",
      caption: "Fail-closed Global AI Kill-Switch enforces $0.00 standby and timed auto-shutoff",
      narration:
        "The Admin Dashboard centers on our fail-closed Global AI Kill-Switch. By default, RadDictation runs in zero-dollar Cloud AI standby while local dictation and deterministic routing remain active. Administrators can enable live Vertex AI and Cloud Speech-to-Text for a timed auto-shutoff window, opt in to clinician-reviewed CDS Assist helpers, monitor token and audio spend in real time, and return to standby at any moment.",
      tailPauseMs: 600,
      run: async (ctx) => {
        await ctx.smoothMoveTo("text=STANDBY MODE");
        await ctx.pause(900);
        await ctx.smoothClick("main button:has-text('Enable AI')");
        await ctx.page.waitForSelector("text=LIVE DEMO MODE", { timeout: 10_000 });
        await ctx.pause(1400);
        await ctx.smoothClick("header button:has-text('CDS:')");
        await ctx.pause(1200);
        await ctx.smoothMoveTo("text=Estimated Spend");
        await ctx.pause(1000);
        await ctx.smoothClick("main button:has-text('Disable AI Immediately')");
        await ctx.page.waitForSelector("text=STANDBY MODE", { timeout: 10_000 });
        await ctx.waitForRemainingBeat();
      },
    },
    {
      id: "a03_base_templates",
      stepBadge: "Step 3 · Templates",
      caption: "Manage structured report templates, anatomical normal baselines, and voice macros",
      narration:
        "Under Base Templates, administrators inspect structured modality templates, anatomical sections, deterministic placeholder tags, and preconfigured voice and hotkey macros. Updating templates centrally keeps reporting standardized across every radiologist without touching clinical code.",
      sectionSlate: {
        eyebrow: "Admin Console · Clinical Configuration",
        title: "Base Templates & Prior Datasets",
        subtitle: "Standardize structured reporting templates and enforce client-side PHI de-identification prior to upload.",
        holdMs: 1400,
      },
      tailPauseMs: 500,
      run: async (ctx) => {
        await ctx.page.goto(`${ctx.baseUrl}/templates`, { waitUntil: "networkidle" });
        await ctx.page.waitForSelector("h1:has-text('Report Templates')", { timeout: 15_000 });
        await ctx.hideSlate();
        await ctx.pause(1200);
        await ctx.smoothMoveTo("text=Anatomical Sections");
        await ctx.pause(1200);
        await ctx.smoothScrollTo("text=Configured Voice");
        await ctx.waitForRemainingBeat();
      },
    },
    {
      id: "a04_prior_datasets_deid",
      stepBadge: "Step 4 · Prior Datasets",
      caption: "Client-side DICOM PS3.15 scrubbing & human verification gate for prior markings",
      narration:
        "In Prior Datasets, all DICOM PS3.15 header scrubbing and image pixel-banner redaction execute strictly inside the browser before any bytes leave the workstation. Extracted prior measurements remain locked in a verification queue until a human reviewer confirms them for longitudinal comparison.",
      tailPauseMs: 500,
      run: async (ctx) => {
        await ctx.smoothClick("header a:has-text('Prior Datasets')");
        await ctx.page.waitForURL(/\/datasets/, { timeout: 15_000 });
        await ctx.page.waitForSelector("h1:has-text('Prior Dataset Uploader')", { timeout: 15_000 });
        await ctx.pause(1200);
        await ctx.smoothMoveTo("label:has-text('Select DICOM')");
        await ctx.pause(1200);
        const verifyArea = ctx.page.locator("text=Verified").first();
        if (await verifyArea.isVisible().catch(() => false)) {
          await ctx.smoothMoveTo("text=Verified");
        }
        await ctx.waitForRemainingBeat();
      },
    },
    {
      id: "a05_style_profiler_dlp",
      stepBadge: "Step 5 · Style Profiler",
      caption: "Run in-memory DLP PHI redaction on historical reports before style extraction",
      narration:
        "The Offline Style and Field Profiler lets administrators onboard each radiologist's personal phrasing and measurement conventions safely. Clicking Run DLP De-Identification scrubs patient names, medical record numbers, dates, and phone numbers in memory first so you can verify zero protected health information remains.",
      sectionSlate: {
        eyebrow: "Admin Console · Personalization & Interoperability",
        title: "Offline Style Profiler & HL7 / FHIR Export",
        subtitle: "De-identify historical reports in memory, extract radiologist style profiles, and validate RIS/PACS payloads.",
        holdMs: 1400,
      },
      tailPauseMs: 500,
      run: async (ctx) => {
        await ctx.page.goto(`${ctx.baseUrl}/profiler`, { waitUntil: "networkidle" });
        await ctx.page.waitForSelector("h1:has-text('Offline Style')", { timeout: 15_000 });
        await ctx.hideSlate();
        await ctx.pause(1000);
        await ctx.smoothClick("button:has-text('Run DLP De-Identification Preview')");
        await ctx.page.waitForSelector("text=Redacted", { timeout: 12_000 });
        await ctx.pause(1500);
        await ctx.smoothMoveTo("text=Redacted");
        await ctx.waitForRemainingBeat();
      },
    },
    {
      id: "a06_style_profiler_extract",
      stepBadge: "Step 6 · Extract Style",
      caption: "Extract unit rules, phrasing conventions, and few-shot pairs—then activate with one click",
      narration:
        "With the reports cleanly scrubbed, clicking Extract Style Rules builds a structured profile capturing unit rules, impression formatting, and few-shot phrasing examples. Activating the profile immediately binds those preferences to the dictation studio.",
      tailPauseMs: 500,
      run: async (ctx) => {
        await ctx.smoothClick("button:has-text('Extract Style Rules')");
        await ctx.page.waitForSelector("text=Extracted Style Profile", { timeout: 12_000 });
        await ctx.pause(1400);
        const activateBtn = ctx.page.locator("button:has-text('Activate')").first();
        if (await activateBtn.isVisible().catch(() => false)) {
          await ctx.smoothClick("button:has-text('Activate')");
        }
        await ctx.waitForRemainingBeat();
      },
    },
    {
      id: "a07_interop_hl7_fhir",
      stepBadge: "Step 7 · HL7 & FHIR",
      caption: "Deterministic HL7v2 ORU^R01 and FHIR R4 DiagnosticReport payloads for RIS/PACS",
      narration:
        "Opening HL7 and FHIR Interoperability generates deterministic HL7 version 2.5.1 ORU-R01 messages alongside standards-compliant FHIR R4 DiagnosticReport JSON straight from session state. PACS and EHR engineers can regenerate, inspect, and copy payloads for downstream integration testing.",
      tailPauseMs: 500,
      run: async (ctx) => {
        await ctx.smoothClick("header a:has-text('HL7 / FHIR')");
        await ctx.page.waitForURL(/\/interop/, { timeout: 15_000 });
        await ctx.page.waitForSelector("text=ORU^R01", { timeout: 12_000 });
        await ctx.pause(1200);
        await ctx.smoothMoveTo("button:has-text('Copy HL7')");
        await ctx.pause(1100);
        await ctx.smoothClick("button:has-text('Copy JSON')");
        await ctx.waitForRemainingBeat();
      },
    },
    {
      id: "a08_modalities_and_users",
      stepBadge: "Step 8 · Users & Pairing",
      caption: "Calibrate 2x2 PACS HUD profiles and issue short-lived workstation pairing tokens",
      narration:
        "Under Modalities and Users, PACS administrators maintain 2-by-2 diagnostic display calibration profiles, provision radiologist roles, and issue five-minute pairing tokens for local workstation agents—with one-click device revocation whenever hardware changes.",
      tailPauseMs: 500,
      run: async (ctx) => {
        await ctx.smoothClick("header a:has-text('Modalities & HUD')");
        await ctx.page.waitForURL(/\/modalities/, { timeout: 15_000 });
        await ctx.pause(2000);
        await ctx.smoothClick("header a:has-text('Users & Pairing')");
        await ctx.page.waitForURL(/\/users/, { timeout: 15_000 });
        await ctx.pause(1500);
        const pairBtn = ctx.page.locator("button:has-text('Issue'), button:has-text('Pair')").first();
        if (await pairBtn.isVisible().catch(() => false)) {
          await ctx.smoothClick("button:has-text('Issue'), button:has-text('Pair')");
        }
        await ctx.waitForRemainingBeat();
      },
    },
    {
      id: "a09_audit_qa_governance",
      stepBadge: "Step 9 · Audit & QA",
      caption: "Configure deterministic QA tolerances and inspect the append-only provenance audit log",
      narration:
        "Finally, Audit and QA provides deterministic transcription verification rules—including numeric mismatch tolerance and voice correlation windows—paired with an immutable, append-only provenance audit log enforced by Firestore Security Rules. Thank you for managing clinical dictation with RadDictation by RadManagement LLC.",
      tailPauseMs: 700,
      run: async (ctx) => {
        await ctx.smoothClick("header a:has-text('Audit & QA')");
        await ctx.page.waitForURL(/\/audit/, { timeout: 15_000 });
        await ctx.page.waitForSelector("h1:has-text('Immutable Provenance Audit Log')", { timeout: 15_000 });
        await ctx.pause(1200);
        await ctx.smoothMoveTo("text=Deterministic Transcription QA Rules");
        await ctx.pause(1400);
        const table = ctx.page.locator("table").first();
        if (await table.isVisible().catch(() => false)) {
          await ctx.smoothScrollTo("table");
        }
        await ctx.waitForRemainingBeat();
      },
    },
  ],
};
