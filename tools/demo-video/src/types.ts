import type { Page } from "playwright-core";

export type VoicePersona = "Kore" | "Charon";

export interface BeatActionContext {
  page: Page;
  baseUrl: string;
  beatDurationSec: number;
  beatStartMs: number;
  setCaption: (stepBadge: string, caption: string) => Promise<void>;
  clearCaption: () => Promise<void>;
  showSlate: (eyebrow: string, title: string, subtitle: string) => Promise<void>;
  hideSlate: () => Promise<void>;
  smoothMoveTo: (selector: string) => Promise<void>;
  smoothClick: (selector: string) => Promise<void>;
  smoothFill: (selector: string, value: string, opts?: { instant?: boolean }) => Promise<void>;
  smoothScrollTo: (selector: string) => Promise<void>;
  pause: (ms: number) => Promise<void>;
  waitForRemainingBeat: (extraTailMs?: number) => Promise<void>;
}

export interface StoryboardBeat {
  id: string;
  stepBadge: string;
  caption: string;
  narration: string;
  sectionSlate?: {
    eyebrow: string;
    title: string;
    subtitle: string;
    holdMs?: number;
  };
  /** Minimum extra breathing room after narration finishes (ms). */
  tailPauseMs?: number;
  run: (ctx: BeatActionContext) => Promise<void>;
}

export interface StoryboardSpec {
  id: "radiologist" | "admin";
  slug: string;
  title: string;
  audience: string;
  voice: VoicePersona;
  brandName: string;
  introEyebrow: string;
  introTitle: string;
  introSubtitle: string;
  closingTitle: string;
  closingSubtitle: string;
  posterAtSec: number;
  /** Optional localStorage key-value pairs seeded in init script before first load. */
  initLocalStorage?: Record<string, string>;
  beats: StoryboardBeat[];
}

export interface SynthesizedBeatAudio {
  beatId: string;
  wavPath: string;
  durationSec: number;
  provider: string;
}

export interface RecordedBeatTiming {
  beatId: string;
  stepBadge: string;
  caption: string;
  narration: string;
  wavPath: string;
  videoStartSec: number;
  durationSec: number;
}
