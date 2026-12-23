import type { StoryboardSpec } from "../types.js";

const SYNTHETIC_WORKLIST_ITEMS = [
  {
    schedule_id: "sched_1_RAD-2026-4410",
    scheduled_time: "08:15",
    accession_number: "RAD-2026-4410",
    patient_label: "Synthetic Case 01 (F 54y)",
    patient_sex: "F",
    patient_age: 54,
    modality: "MRI",
    exam_name: "MRI Abdomen and Pelvis w/wo Contrast",
    template_id: "mri_abdomen_pelvis",
    indication: "Evaluate incidental hepatic lesion and right renal mass",
    prior_date: "2025-09-18",
    prior_summary: "Prior ultrasound showed 1.4 cm echogenic right renal lesion and gallstones",
  },
  {
    schedule_id: "sched_2_RAD-2026-4422",
    scheduled_time: "08:35",
    accession_number: "RAD-2026-4422",
    patient_label: "Synthetic Case 02 (F 62y)",
    patient_sex: "F",
    patient_age: 62,
    modality: "CT_CAP",
    exam_name: "CT Chest Abdomen Pelvis w/ Contrast",
    template_id: "ct_cap_default",
    indication: "Oncologic staging and RUL pulmonary nodule surveillance",
    prior_date: "2025-06-14",
    prior_summary: "Prior 14.2 mm RUL nodule and 21.4 mm Segment VII hepatic cyst",
  },
  {
    schedule_id: "sched_3_RAD-2026-4435",
    scheduled_time: "08:50",
    accession_number: "RAD-2026-4435",
    patient_label: "Synthetic Case 03 (M 58y)",
    patient_sex: "M",
    patient_age: 58,
    modality: "CT",
    exam_name: "CT Pulmonary Angiography (Chest PE)",
    template_id: "ct_chest_pe",
    indication: "Acute dyspnea and tachycardia; rule out PE",
    prior_date: null,
    prior_summary: null,
  },
  {
    schedule_id: "sched_4_RAD-2026-4448",
    scheduled_time: "09:10",
    accession_number: "RAD-2026-4448",
    patient_label: "Synthetic Case 04 (M 69y)",
    patient_sex: "M",
    patient_age: 69,
    modality: "MRI",
    exam_name: "MRI Brain w/wo Contrast",
    template_id: "mri_brain",
    indication: "Left facial droop and mild dysarthria",
    prior_date: null,
    prior_summary: null,
  },
  {
    schedule_id: "sched_5_RAD-2026-4461",
    scheduled_time: "09:25",
    accession_number: "RAD-2026-4461",
    patient_label: "Synthetic Case 05 (M 64y)",
    patient_sex: "M",
    patient_age: 64,
    modality: "XR",
    exam_name: "Chest Radiograph PA and Lateral",
    template_id: "chest_xray",
    indication: "Productive cough and fever; evaluate for pneumonia",
    prior_date: "2026-01-12",
    prior_summary: "Clear lungs on prior radiograph",
  },
];

export const radiologistStoryboard: StoryboardSpec = {
  id: "radiologist",
  slug: "raddictation-radiologist-walkthrough",
  title: "Radiologist Dictation & Worklist Walkthrough",
  audience: "Radiologists & Reading-Room Clinicians",
  voice: "Kore",
  brandName: "RadDictation by RadManagement LLC",
  introEyebrow: "RadDictation by RadManagement LLC · Clinician Guide",
  introTitle: "Radiologist Dictation & Worklist Walkthrough",
  introSubtitle:
    "Select your scheduled study, auto-match structured templates, dictate hands-free with baseline override, and finalize RIS-ready reports.",
  closingTitle: "Ready for Faster, Cleaner Clinical Reporting",
  closingSubtitle:
    "RadDictation by RadManagement LLC — Strictly Non-SaMD structured dictation with deterministic rendering, ambient speech filtering, and full human review gates.",
  posterAtSec: 60,
  initLocalStorage: {
    radscribe_worklist_schedule_v4: JSON.stringify(SYNTHETIC_WORKLIST_ITEMS),
  },
  beats: [
    {
      id: "r01_worklist_overview",
      stepBadge: "Step 1 · Worklist",
      caption: "Review your scheduled reading-room worklist with accession numbers and prior summaries",
      narration:
        "Welcome to RadDictation by RadManagement LLC. Radiologists start on a clean, distraction-free Exam Worklist displaying today's scheduled studies with modality filters, accession numbers, clinical indications, and prior study summaries—ready for immediate reporting.",
      tailPauseMs: 500,
      run: async (ctx) => {
        await ctx.page.waitForSelector("text=RAD-2026-4410", { timeout: 15_000 });
        await ctx.setCaption(
          "Step 1 · Worklist",
          "Review your scheduled reading-room worklist with accession numbers and prior summaries"
        );
        await ctx.hideSlate();
        await ctx.pause(1500);
        await ctx.smoothMoveTo("button:has-text('MRI (2)')");
        await ctx.pause(1000);
        await ctx.smoothMoveTo("div:has-text('RAD-2026-4422') >> nth=0");
        await ctx.waitForRemainingBeat();
      },
    },
    {
      id: "r02_exam_template_mapping",
      stepBadge: "Step 2 · Auto-Template",
      caption: "Selecting a scheduled study automatically maps its structured base template",
      narration:
        "Clicking any scheduled study automatically maps its base template, patient demographics, and clinical history. Here, selecting our MRI Abdomen and Pelvis study immediately locks in the structured Abdomen and Pelvis template along with modality-matched sub-templates on the right.",
      tailPauseMs: 500,
      run: async (ctx) => {
        await ctx.smoothClick("div:has-text('RAD-2026-4410') >> nth=0");
        await ctx.pause(900);
        await ctx.smoothMoveTo("aside");
        await ctx.pause(900);
        await ctx.smoothMoveTo("button:has-text('Both Monitors')");
        await ctx.waitForRemainingBeat();
      },
    },
    {
      id: "r03_preselect_macro_launch",
      stepBadge: "Step 3 · Launch Study",
      caption: "Optionally pre-select sub-templates and launch directly into full-width dictation",
      narration:
        "You can pre-select common sub-templates before opening the case, or let RadDictation automatically apply them when you speak them naturally. Let's choose Dual-Monitor capture and launch directly into the dictation workspace.",
      tailPauseMs: 600,
      run: async (ctx) => {
        const macroBtn = ctx.page.locator("aside button:has-text('Mild Hepatic Steatosis')").first();
        if (await macroBtn.isVisible().catch(() => false)) {
          await ctx.smoothClick("aside button:has-text('Mild Hepatic Steatosis')");
        }
        await ctx.pause(600);
        await ctx.smoothClick("aside button:has-text('Start Dictation')");
        await ctx.page.waitForURL(/\/session\//, { timeout: 15_000 });
        await ctx.page.waitForSelector("text=Live Sync", { timeout: 15_000 });
        await ctx.waitForRemainingBeat();
      },
    },
    {
      id: "r04_workspace_bubble_bar",
      stepBadge: "Step 4 · Full-Width UI",
      caption: "Compact bubble selectors maximize viewport space for the active report",
      narration:
        "Inside the workspace, the full screen is dedicated to your active report and live RIS preview. Compact bubble selectors along the top give one-click access to your microphone, diagnostic display selection, PACS markings and verified priors, and the verbatim dictation log—without stealing horizontal reading room space.",
      tailPauseMs: 500,
      run: async (ctx) => {
        await ctx.smoothMoveTo("button:has-text('Dictate (F9)'), button:has-text('Listening (F9)')");
        await ctx.pause(900);
        await ctx.smoothMoveTo("button:has-text('Both')");
        await ctx.pause(900);
        await ctx.smoothMoveTo("button:has-text('PACS & Prior')");
        await ctx.pause(900);
        await ctx.smoothMoveTo("button:has-text('Log (')");
        await ctx.waitForRemainingBeat();
      },
    },
    {
      id: "r05_multiclause_override",
      stepBadge: "Step 5 · Smart Routing",
      caption: "Free-speech findings route automatically and override normal baseline text",
      narration:
        "Simply begin speaking naturally, even across multiple organs in a single breath. When we dictate cholelithiasis, a 1.4 centimeter right kidney angiomyolipoma, and prior splenectomy, RadDictation routes each clause to its exact anatomical section and cleanly replaces the normal baseline text while keeping every unmentioned organ intact.",
      tailPauseMs: 600,
      run: async (ctx) => {
        const inputSel = "form input[type='text']";
        await ctx.smoothFill(
          inputSel,
          "Cholelithiasis without wall thickening. Right kidney angiomyolipoma measures 1.4 cm. Prior splenectomy."
        );
        await ctx.smoothClick("button[aria-label='Send utterance']");
        await ctx.page.waitForSelector("text=Cholelithiasis without wall thickening.", { timeout: 10_000 });
        await ctx.pause(1200);
        await ctx.smoothMoveTo("text=1.4 cm");
        await ctx.waitForRemainingBeat();
      },
    },
    {
      id: "r06_ambient_speech_filter",
      stepBadge: "Step 6 · Noise Filter",
      caption: "Non-clinical ambient speech is automatically omitted—never dumped into a field",
      narration:
        "What about side conversation or background chatter in the reading room? If someone says 'The dog ran very fast,' RadDictation detects that it contains no clinical anatomy or radiology vocabulary and omits it completely—leaving the liver and every other report field untouched, while logging the ignored phrase for transparency.",
      tailPauseMs: 500,
      run: async (ctx) => {
        const inputSel = "form input[type='text']";
        await ctx.smoothFill(inputSel, "The dog ran very fast.");
        await ctx.smoothClick("button[aria-label='Send utterance']");
        await ctx.pause(900);
        await ctx.smoothClick("button:has-text('Log (')");
        await ctx.page.waitForSelector("text=Omitted · Non-clinical", { timeout: 8_000 });
        await ctx.pause(2400);
        await ctx.smoothClick("button:has-text('Log (')");
        await ctx.waitForRemainingBeat();
      },
    },
    {
      id: "r07_subtemplates_and_undo",
      stepBadge: "Step 7 · Sub-Templates",
      caption: "Insert standardized sub-templates with one click or natural speech, with instant undo",
      narration:
        "Common incidental findings can be inserted in a single click from the sub-template ribbon or triggered naturally by voice. Let's insert a standardized Simple Renal Cyst sub-template, and notice you can always press F8 or say 'Scratch that' to undo any change immediately.",
      tailPauseMs: 500,
      run: async (ctx) => {
        const bubble = ctx.page
          .locator("button:has-text('Simple / Bosniak I-II Renal Cyst'), button:has-text('Hepatic Hemangioma')")
          .first();
        if (await bubble.isVisible().catch(() => false)) {
          await ctx.smoothClick("button:has-text('Hepatic Hemangioma'), button:has-text('Simple / Bosniak I-II Renal Cyst')");
          await ctx.pause(1100);
        }
        await ctx.smoothMoveTo("button:has-text('Scratch (F8)')");
        await ctx.waitForRemainingBeat();
      },
    },
    {
      id: "r08_pacs_prior_drawer",
      stepBadge: "Step 8 · PACS & Prior",
      caption: "Open the compact PACS & Prior drawer on demand for caliper measurements and priors",
      narration:
        "Whenever you need dual-monitor caliper measurements, verified prior studies, or patient sex and age adjustments, tap the PACS and Prior bubble. Captured Monitor 1 and Monitor 2 markings appear right alongside verified priors, and closing the drawer immediately restores full-width reporting.",
      tailPauseMs: 500,
      run: async (ctx) => {
        await ctx.smoothClick("button:has-text('PACS & Prior')");
        await ctx.page.waitForSelector("text=Captured PACS Markings", { timeout: 8_000 });
        await ctx.pause(900);
        await ctx.smoothClick("button:has-text('M1')");
        await ctx.pause(1200);
        await ctx.smoothClick("button:has-text('PACS & Prior')");
        await ctx.waitForRemainingBeat();
      },
    },
    {
      id: "r09_create_accept_impression",
      stepBadge: "Step 9 · Voice Commands",
      caption: "Say 'Create Impression' to synthesize an editable draft and 'Accept Impression' to insert",
      narration:
        "Natural voice commands accelerate sign-off. Saying 'Create Impression' synthesizes a numbered Impression draft directly from your abnormal findings inside an editable clinician review card. Once verified, say 'Accept Impression' or click Accept to populate the Impression field and clear the Pre-Sign Parity Gate.",
      tailPauseMs: 600,
      run: async (ctx) => {
        const inputSel = "form input[type='text']";
        await ctx.smoothFill(inputSel, "Create Impression");
        await ctx.smoothClick("button[aria-label='Send utterance']");
        await ctx.page.waitForSelector("text=Synthesized Impression Draft", { timeout: 10_000 });
        await ctx.pause(1600);
        await ctx.smoothClick("button:has-text('Accept Impression')");
        await ctx.pause(1000);
        await ctx.waitForRemainingBeat();
      },
    },
    {
      id: "r10_final_report_copy",
      stepBadge: "Step 10 · RIS Export",
      caption: "Deterministic plain-text report with Abdomen/Pelvis structure—ready to copy or export",
      narration:
        "On the right, your live RIS and PACS preview renders deterministically with exact Abdomen and Pelvis section headers and zero free-form hallucinated prose. One click copies the finished report to your clipboard for immediate sign-off. Thank you for reading with RadDictation by RadManagement LLC.",
      tailPauseMs: 700,
      run: async (ctx) => {
        await ctx.smoothMoveTo("text=ABDOMEN:");
        await ctx.pause(1200);
        await ctx.smoothClick("button:has-text('Copy')");
        await ctx.waitForRemainingBeat();
      },
    },
  ],
};
