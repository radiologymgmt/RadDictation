/**
 * Client-side worklist & dictation launch preferences store (localStorage backed).
 * Allows the Radiologist Worklist landing page (/) to launch /session/[id] preloaded with:
 * - Selected scheduled exam (accession, demographics, indication, prior summary)
 * - Auto-matched (or overridden) Base Template
 * - Pre-selected Sub-Templates / Macros
 * - Active Diagnostic Display selection (Monitor 1 / Monitor 2 / Both)
 */

import { DEFAULT_EXAM_SCHEDULE } from "./scheduleCsv";
import type { ExamScheduleItem } from "./types";
import type { MonitorSelectionMode } from "../transport/loopbackWs";

const SCHEDULE_KEY = "radscribe_worklist_schedule_v3";
const LAUNCH_KEY = "radscribe_pending_launch_v3";

export interface PendingDictationLaunch {
  sessionId: string;
  exam: ExamScheduleItem;
  templateId: string;
  preselectedMacroIds: string[];
  monitorMode: MonitorSelectionMode;
  autoApplySubTemplates: boolean;
  createdAtMs: number;
}

export function loadSavedWorklist(): ExamScheduleItem[] {
  if (typeof window === "undefined") return DEFAULT_EXAM_SCHEDULE;
  try {
    const raw = window.localStorage.getItem(SCHEDULE_KEY);
    if (!raw) return DEFAULT_EXAM_SCHEDULE;
    const parsed = JSON.parse(raw) as ExamScheduleItem[];
    return Array.isArray(parsed) && parsed.length > 0 ? parsed : DEFAULT_EXAM_SCHEDULE;
  } catch {
    return DEFAULT_EXAM_SCHEDULE;
  }
}

export function saveWorklist(items: ExamScheduleItem[]): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(SCHEDULE_KEY, JSON.stringify(items));
  } catch {
    // ignore storage quota errors
  }
}

export function savePendingLaunch(launch: PendingDictationLaunch): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(LAUNCH_KEY, JSON.stringify(launch));
  } catch {
    // ignore
  }
}

export function consumePendingLaunch(sessionId: string): PendingDictationLaunch | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(LAUNCH_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as PendingDictationLaunch;
    if (parsed.sessionId === sessionId) {
      window.localStorage.removeItem(LAUNCH_KEY);
      return parsed;
    }
    return null;
  } catch {
    return null;
  }
}
