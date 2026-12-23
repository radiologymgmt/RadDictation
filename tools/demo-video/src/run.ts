import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";
import { compositeVideoWithAudio, extractPosterAndKeyframes, writeCaptionFiles } from "./compositor.js";
import { startIsolatedDemoStack } from "./demoServer.js";
import {
  attachStudioOverlay,
  clearCaption,
  ensureOverlay,
  hideSlate,
  setCaption,
  showSlate,
  smoothClick,
  smoothFill,
  smoothMoveTo,
  smoothScrollTo,
} from "./overlay.js";
import { adminStoryboard } from "./storyboards/admin.js";
import { radiologistStoryboard } from "./storyboards/radiologist.js";
import { loadLocalEnv, synthesizeBeatAudios } from "./tts.js";
import type { BeatActionContext, RecordedBeatTiming, StoryboardSpec } from "./types.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const TOOL_ROOT = path.resolve(__dirname, "..");
const REPO_ROOT = path.resolve(TOOL_ROOT, "..", "..");
const OUTPUT_DIR = path.join(TOOL_ROOT, "output");
const AUDIO_CACHE_DIR = path.join(OUTPUT_DIR, "cache");
const RAW_VIDEO_DIR = path.join(OUTPUT_DIR, "raw");
const FINAL_DIR = path.join(OUTPUT_DIR, "final");
const KEYFRAMES_DIR = path.join(OUTPUT_DIR, "keyframes");

async function recordStoryboard(spec: StoryboardSpec, baseUrl: string): Promise<{
  mp4Path: string;
  srtPath: string;
  vttPath: string;
  posterPath: string;
  keyframes: string[];
  totalDurationSec: number;
}> {
  console.log(`\n=============================================================`);
  console.log(`Recording: ${spec.title} (${spec.slug}) · Voice: ${spec.voice}`);
  console.log(`=============================================================`);

  // 1. Audio-first TTS synthesis (cached by content hash)
  const audioMap = await synthesizeBeatAudios(spec.beats, spec.voice, AUDIO_CACHE_DIR);

  fs.mkdirSync(RAW_VIDEO_DIR, { recursive: true });
  fs.mkdirSync(FINAL_DIR, { recursive: true });

  // 2. Launch locally installed Chrome at 1280x720 HD
  const browser = await chromium.launch({
    channel: "chrome",
    headless: true,
    args: ["--disable-blink-features=AutomationControlled", "--autoplay-policy=no-user-gesture-required"],
  });

  const context = await browser.newContext({
    viewport: { width: 1280, height: 720 },
    deviceScaleFactor: 1,
    recordVideo: {
      dir: RAW_VIDEO_DIR,
      size: { width: 1280, height: 720 },
    },
  });

  await attachStudioOverlay(context);
  if (spec.initLocalStorage) {
    await context.addInitScript((entries: Record<string, string>) => {
      for (const [k, v] of Object.entries(entries)) {
        if (!window.localStorage.getItem(k)) {
          window.localStorage.setItem(k, v);
        }
      }
    }, spec.initLocalStorage);
  }
  const page = await context.newPage();
  const videoHandle = page.video();
  const recordStartEpochMs = Date.now();

  // Seed clean initial frame with branded Intro Slate and trim pre-slate navigation blank frames
  await page.goto(`${baseUrl}/`, { waitUntil: "domcontentloaded" });
  await ensureOverlay(page);
  await showSlate(page, spec.introEyebrow, spec.introTitle, spec.introSubtitle);
  await page.waitForTimeout(450);
  const trimStartSec = Math.max(0, (Date.now() - recordStartEpochMs) / 1000);
  await page.waitForTimeout(2600);

  const timings: RecordedBeatTiming[] = [];

  for (const beat of spec.beats) {
    const audio = audioMap.get(beat.id);
    if (!audio) throw new Error(`Missing synthesized audio for beat ${beat.id}`);

    // Optional section transition slate before beat narration begins
    if (beat.sectionSlate) {
      await clearCaption(page);
      await showSlate(page, beat.sectionSlate.eyebrow, beat.sectionSlate.title, beat.sectionSlate.subtitle);
      await page.waitForTimeout(beat.sectionSlate.holdMs ?? 1400);
    }

    const beatStartMs = Date.now();
    const videoStartSec = (beatStartMs - recordStartEpochMs) / 1000;
    const tailMs = beat.tailPauseMs ?? 500;

    timings.push({
      beatId: beat.id,
      stepBadge: beat.stepBadge,
      caption: beat.caption,
      narration: beat.narration,
      wavPath: audio.wavPath,
      videoStartSec,
      durationSec: audio.durationSec,
    });

    await setCaption(page, beat.stepBadge, beat.caption);
    console.log(`[record] Beat ${beat.id} @ ${videoStartSec.toFixed(2)}s (audio ${audio.durationSec.toFixed(2)}s)`);

    const ctx: BeatActionContext = {
      page,
      baseUrl,
      beatDurationSec: audio.durationSec,
      beatStartMs,
      setCaption: (badge, cap) => setCaption(page, badge, cap),
      clearCaption: () => clearCaption(page),
      showSlate: (eyebrow, title, subtitle) => showSlate(page, eyebrow, title, subtitle),
      hideSlate: () => hideSlate(page),
      smoothMoveTo: async (sel) => {
        await smoothMoveTo(page, sel);
      },
      smoothClick: (sel) => smoothClick(page, sel),
      smoothFill: (sel, val, opts) => smoothFill(page, sel, val, opts),
      smoothScrollTo: (sel) => smoothScrollTo(page, sel),
      pause: (ms) => page.waitForTimeout(ms),
      waitForRemainingBeat: async (extraTailMs?: number) => {
        const targetMs = Math.round(audio.durationSec * 1000) + (extraTailMs ?? tailMs);
        const elapsed = Date.now() - beatStartMs;
        if (elapsed < targetMs) {
          await page.waitForTimeout(targetMs - elapsed);
        }
      },
    };

    await beat.run(ctx);
    // Guarantee zero overlap with next beat's audio
    await ctx.waitForRemainingBeat(tailMs);
  }

  // Closing branded slate
  await clearCaption(page);
  await showSlate(page, spec.brandName, spec.closingTitle, spec.closingSubtitle);
  await page.waitForTimeout(3000);

  const totalDurationSec = (Date.now() - recordStartEpochMs) / 1000;

  await page.close();
  await context.close();
  await browser.close();

  const rawVideoPath = await videoHandle?.path();
  if (!rawVideoPath || !fs.existsSync(rawVideoPath)) {
    throw new Error(`Playwright did not produce a raw video file for ${spec.slug}`);
  }

  const mp4Path = path.join(FINAL_DIR, `${spec.slug}.mp4`);
  const srtPath = path.join(FINAL_DIR, `${spec.slug}.srt`);
  const vttPath = path.join(FINAL_DIR, `${spec.slug}.vtt`);
  const posterPath = path.join(FINAL_DIR, `${spec.slug}-poster.png`);
  const timingsPath = path.join(FINAL_DIR, `${spec.slug}.timings.json`);

  fs.writeFileSync(
    timingsPath,
    JSON.stringify({ rawVideoPath, totalDurationSec, trimStartSec, timings }, null, 2),
    "utf8"
  );

  const shiftedTimings = timings.map((t) => ({
    ...t,
    videoStartSec: Math.max(0, t.videoStartSec - trimStartSec),
  }));

  compositeVideoWithAudio({
    rawVideoPath,
    timings,
    outputMp4Path: mp4Path,
    totalDurationSec,
    trimStartSec,
  });

  writeCaptionFiles(shiftedTimings, srtPath, vttPath);

  const keyframes = extractPosterAndKeyframes({
    mp4Path,
    posterPath,
    posterAtSec: Math.min(spec.posterAtSec, Math.max(5, totalDurationSec * 0.4)),
    keyframesDir: KEYFRAMES_DIR,
    slug: spec.slug,
    keyframeTimestampsSec: [
      Math.max(1.2, totalDurationSec * 0.015), // Intro slate
      totalDurationSec * 0.28,                 // Early core UI
      totalDurationSec * 0.58,                 // Mid active interaction
      totalDurationSec * 0.86,                 // Late review / export
    ],
  });

  const sizeMb = (fs.statSync(mp4Path).size / (1024 * 1024)).toFixed(2);
  console.log(`[done] ${spec.slug}.mp4 (${sizeMb} MB, ${totalDurationSec.toFixed(1)}s)`);
  console.log(`       SRT: ${srtPath}`);
  console.log(`       VTT: ${vttPath}`);
  console.log(`       Poster: ${posterPath}`);
  console.log(`       Keyframes: ${keyframes.join(", ")}`);

  return { mp4Path, srtPath, vttPath, posterPath, keyframes, totalDurationSec };
}

async function main(): Promise<void> {
  loadLocalEnv(TOOL_ROOT);
  const target = (process.argv[2] || "all").toLowerCase();
  const specs: StoryboardSpec[] =
    target === "radiologist"
      ? [radiologistStoryboard]
      : target === "admin"
        ? [adminStoryboard]
        : [radiologistStoryboard, adminStoryboard];

  const stack = await startIsolatedDemoStack(REPO_ROOT);
  try {
    for (const spec of specs) {
      await recordStoryboard(spec, stack.baseUrl);
    }
  } finally {
    await stack.stop();
  }
}

main().catch((err) => {
  console.error("[demo-video] Fatal error:", err);
  process.exit(1);
});
