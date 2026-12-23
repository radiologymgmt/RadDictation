import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { GoogleGenAI } from "@google/genai";
import type { StoryboardBeat, SynthesizedBeatAudio, VoicePersona } from "./types.js";

const GCLOUD_CMD =
  process.env.GCLOUD_CMD ||
  "C:\\Users\\nicholas.hopkins\\AppData\\Local\\Google\\Cloud SDK\\google-cloud-sdk\\bin\\gcloud.cmd";
const GCP_PROJECT = process.env.GCP_TTS_PROJECT || "raddictation";
const GCP_ACCOUNT = process.env.GCP_TTS_ACCOUNT || "nicholas.hopkins@radmgmt.org";

const CHIRP3_VOICE_MAP: Record<VoicePersona, string> = {
  Kore: "en-US-Chirp3-HD-Kore",
  Charon: "en-US-Chirp3-HD-Charon",
};

/**
 * Adjust radiology acronyms for natural spoken pronunciation in TTS only
 * (closed captions .srt/.vtt retain proper clinical spelling: PACS, RIS).
 */
function applyClinicalPronunciation(text: string): string {
  return text
    .replace(/\bPACS\b/g, "Packs")
    .replace(/\bRIS\b/g, "Riss");
}

let cachedAccessToken: { token: string; fetchedAt: number } | null = null;
let geminiTtsDisabled = false;

/** Load optional local .env file inside tools/demo-video without adding dotenv dependency. */
export function loadLocalEnv(toolRoot: string): void {
  const envPath = path.join(toolRoot, ".env");
  if (!fs.existsSync(envPath)) return;
  const lines = fs.readFileSync(envPath, "utf8").split(/\r?\n/);
  for (const raw of lines) {
    const line = raw.trim();
    if (!line || line.startsWith("#")) continue;
    const eq = line.indexOf("=");
    if (eq <= 0) continue;
    const key = line.slice(0, eq).trim();
    let val = line.slice(eq + 1).trim();
    if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
      val = val.slice(1, -1);
    }
    if (!process.env[key]) process.env[key] = val;
  }
}

/** Wrap raw 24 kHz 16-bit mono PCM bytes into a standard RIFF WAV container. */
function wrapPcm16AsWav(pcm: Buffer, sampleRate = 24000, channels = 1, bitsPerSample = 16): Buffer {
  const byteRate = (sampleRate * channels * bitsPerSample) / 8;
  const blockAlign = (channels * bitsPerSample) / 8;
  const header = Buffer.alloc(44);
  header.write("RIFF", 0);
  header.writeUInt32LE(36 + pcm.length, 4);
  header.write("WAVE", 8);
  header.write("fmt ", 12);
  header.writeUInt32LE(16, 16);
  header.writeUInt16LE(1, 20); // PCM
  header.writeUInt16LE(channels, 22);
  header.writeUInt32LE(sampleRate, 24);
  header.writeUInt32LE(byteRate, 28);
  header.writeUInt16LE(blockAlign, 32);
  header.writeUInt16LE(bitsPerSample, 34);
  header.write("data", 36);
  header.writeUInt32LE(pcm.length, 40);
  return Buffer.concat([header, pcm]);
}

/** Parse exact audio duration directly from a RIFF WAV header (no external probes required). */
export function getWavDurationSec(wavPath: string): number {
  const buf = fs.readFileSync(wavPath);
  if (buf.length < 44 || buf.toString("ascii", 0, 4) !== "RIFF") {
    throw new Error(`Invalid WAV file: ${wavPath}`);
  }
  let offset = 12;
  let byteRate = 0;
  let dataSize = 0;
  while (offset + 8 <= buf.length) {
    const chunkId = buf.toString("ascii", offset, offset + 4);
    const chunkSize = buf.readUInt32LE(offset + 4);
    if (chunkId === "fmt ") {
      byteRate = buf.readUInt32LE(offset + 16);
    } else if (chunkId === "data") {
      dataSize = chunkSize;
      break;
    }
    offset += 8 + chunkSize + (chunkSize % 2);
  }
  if (!byteRate || !dataSize) {
    throw new Error(`Could not parse fmt/data chunks in WAV: ${wavPath}`);
  }
  return dataSize / byteRate;
}

function getGcloudAccessToken(): string {
  const now = Date.now();
  if (cachedAccessToken && now - cachedAccessToken.fetchedAt < 20 * 60 * 1000) {
    return cachedAccessToken.token;
  }
  const out = execFileSync(
    process.platform === "win32" ? "cmd.exe" : GCLOUD_CMD,
    process.platform === "win32"
      ? ["/c", GCLOUD_CMD, "auth", "print-access-token", `--account=${GCP_ACCOUNT}`, "--quiet"]
      : ["auth", "print-access-token", `--account=${GCP_ACCOUNT}`, "--quiet"],
    { encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] }
  ).trim();
  if (!out) {
    throw new Error(`Failed to get gcloud access token for ${GCP_ACCOUNT}`);
  }
  cachedAccessToken = { token: out, fetchedAt: now };
  return out;
}

async function synthesizeWithGeminiTts(text: string, voice: VoicePersona): Promise<Buffer> {
  const apiKey = process.env.GEMINI_API_KEY?.trim();
  if (!apiKey || geminiTtsDisabled) {
    throw new Error("GEMINI_API_KEY not configured");
  }
  const ai = new GoogleGenAI({ apiKey });
  const response = await ai.models.generateContent({
    model: "gemini-3.8-flash-tts",
    contents: [
      {
        role: "user",
        parts: [
          {
            text: `Read the following clinical product narration clearly, naturally, and at a steady executive walkthrough pace:\n\n${text}`,
          },
        ],
      },
    ],
    config: {
      responseModalities: ["AUDIO"],
      speechConfig: {
        voiceConfig: {
          prebuiltVoiceConfig: { voiceName: voice },
        },
      },
    } as Record<string, unknown>,
  });

  const parts = response.candidates?.[0]?.content?.parts ?? [];
  for (const part of parts) {
    const inline = (part as { inlineData?: { data?: string; mimeType?: string } }).inlineData;
    if (inline?.data) {
      const raw = Buffer.from(inline.data, "base64");
      if (inline.mimeType?.includes("wav") || raw.toString("ascii", 0, 4) === "RIFF") {
        return raw;
      }
      return wrapPcm16AsWav(raw, 24000, 1, 16);
    }
  }
  throw new Error("Gemini TTS response contained no inline audio data");
}

async function synthesizeWithCloudTtsChirp3(text: string, voice: VoicePersona): Promise<Buffer> {
  const token = getGcloudAccessToken();
  const voiceName = CHIRP3_VOICE_MAP[voice];
  const res = await fetch("https://texttospeech.googleapis.com/v1/text:synthesize", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "X-Goog-User-Project": GCP_PROJECT,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      input: { text },
      voice: {
        languageCode: "en-US",
        name: voiceName,
      },
      audioConfig: {
        audioEncoding: "LINEAR16",
        sampleRateHertz: 24000,
        speakingRate: 1.0,
      },
    }),
  });

  if (!res.ok) {
    const errText = await res.text();
    throw new Error(`Cloud TTS Chirp 3 HD failed (${res.status}): ${errText}`);
  }
  const data = (await res.json()) as { audioContent?: string };
  if (!data.audioContent) {
    throw new Error("Cloud TTS returned empty audioContent");
  }
  const raw = Buffer.from(data.audioContent, "base64");
  return raw.toString("ascii", 0, 4) === "RIFF" ? raw : wrapPcm16AsWav(raw, 24000, 1, 16);
}

export async function synthesizeBeatAudios(
  beats: StoryboardBeat[],
  voice: VoicePersona,
  cacheDir: string
): Promise<Map<string, SynthesizedBeatAudio>> {
  fs.mkdirSync(cacheDir, { recursive: true });
  const results = new Map<string, SynthesizedBeatAudio>();

  for (const beat of beats) {
    const spokenText = applyClinicalPronunciation(beat.narration.trim());
    const hash = crypto
      .createHash("sha256")
      .update(`${voice}::${spokenText}`)
      .digest("hex")
      .slice(0, 16);
    const wavPath = path.join(cacheDir, `${beat.id}_${voice.toLowerCase()}_${hash}.wav`);

    let provider = "cache";
    if (!fs.existsSync(wavPath)) {
      let wavBytes: Buffer | null = null;
      if (process.env.GEMINI_API_KEY?.trim() && !geminiTtsDisabled) {
        try {
          wavBytes = await synthesizeWithGeminiTts(spokenText, voice);
          provider = "gemini-3.8-flash-tts";
        } catch (err) {
          console.warn(
            `[tts] Gemini 3.8 Flash TTS unavailable (${err instanceof Error ? err.message : String(err)}); falling back to Google Cloud TTS Chirp 3 HD (${CHIRP3_VOICE_MAP[voice]}).`
          );
          geminiTtsDisabled = true;
        }
      }
      if (!wavBytes) {
        wavBytes = await synthesizeWithCloudTtsChirp3(spokenText, voice);
        provider = CHIRP3_VOICE_MAP[voice];
      }
      fs.writeFileSync(wavPath, wavBytes);
    }

    const durationSec = getWavDurationSec(wavPath);
    console.log(`[tts] ${beat.id} (${voice}, ${provider}): ${durationSec.toFixed(2)}s`);
    results.set(beat.id, { beatId: beat.id, wavPath, durationSec, provider });
  }

  return results;
}
