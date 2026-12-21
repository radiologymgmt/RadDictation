import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { compositeVideoWithAudio, extractPosterAndKeyframes, writeCaptionFiles } from "./compositor.js";
import { adminStoryboard } from "./storyboards/admin.js";
import type { RecordedBeatTiming } from "./types.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const TOOL_ROOT = path.resolve(__dirname, "..");

async function main() {
  const finalDir = path.join(TOOL_ROOT, "output", "final");
  const keyframesDir = path.join(TOOL_ROOT, "output", "keyframes");
  const admSlug = adminStoryboard.slug;
  const admTimingsFile = path.join(finalDir, `${admSlug}.timings.json`);
  const admSaved = JSON.parse(fs.readFileSync(admTimingsFile, "utf8")) as {
    rawVideoPath: string;
    totalDurationSec: number;
    timings: RecordedBeatTiming[];
  };

  const trimStartSec = 3.8;
  const admMp4 = path.join(finalDir, `${admSlug}.mp4`);
  const shiftedTimings = admSaved.timings.map((t) => ({
    ...t,
    videoStartSec: Math.max(0, t.videoStartSec - trimStartSec),
  }));

  compositeVideoWithAudio({
    rawVideoPath: admSaved.rawVideoPath,
    timings: admSaved.timings,
    outputMp4Path: admMp4,
    totalDurationSec: admSaved.totalDurationSec,
    trimStartSec,
  });

  writeCaptionFiles(shiftedTimings, path.join(finalDir, `${admSlug}.srt`), path.join(finalDir, `${admSlug}.vtt`));

  const admKfs = extractPosterAndKeyframes({
    mp4Path: admMp4,
    posterPath: path.join(finalDir, `${admSlug}-poster.png`),
    posterAtSec: 32,
    keyframesDir,
    slug: admSlug,
    keyframeTimestampsSec: [1.0, 32, 108, 180],
  });

  const admSizeMb = (fs.statSync(admMp4).size / (1024 * 1024)).toFixed(2);
  console.log(`[recomposite-admin] Done (${admSizeMb} MB):`, admKfs);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
