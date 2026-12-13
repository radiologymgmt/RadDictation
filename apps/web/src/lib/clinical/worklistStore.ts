/**
 * Client-side worklist & dictation launch preferences store (localStorage backed).
 * Starts empty (no demo studies) until the radiologist uploads a worklist CSV.
 */

import type { ExamScheduleItem } from "./types";
import type { MonitorSelectionMode } from "../transport/loopbackWs";

const SCHEDULE_KEY = "radscribe_worklist_schedule_v4";
const LAUNCH_KEY = "radscribe_pending_launch_v4";

export interface PendingDictationLaunch {
  sessionId: string;
  exam: ExamScheduleItem | null;
  templateId: string;
  preselectedMacroIds: string[];
  monitorMode: MonitorSelectionMode;
  autoApplySubTemplates: boolean;
  createdAtMs: number;
}

export function loadSavedWorklist(): ExamScheduleItem[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(SCHEDULE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as ExamScheduleItem[];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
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

export function clearWorklist(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(SCHEDULE_KEY);
  } catch {
    // ignore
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
