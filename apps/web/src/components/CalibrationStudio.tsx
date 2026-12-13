"use client";

import React, { useRef, useState } from "react";
import { Download, Monitor, Upload } from "lucide-react";

interface BoxDraft {
  label: string;
  kind: "viewport" | "hud_se_im" | "hud_date" | "phi_mask";
  x: number;
  y: number;
  width: number;
  height: number;
}

type MonitorTab = "monitor_1" | "monitor_2";
type MonitorSelectionMode = "monitor_1" | "monitor_2" | "both";

interface MonitorDraftConfig {
  monitor_id: MonitorTab;
  label: string;
  layoutMode: "2x2" | "1x2" | "1x1";
  studyContextHint: "CURRENT" | "PRIOR" | "UNKNOWN";
  dpiScale: number;
  imageUrl: string | null;
  boxes: BoxDraft[];
}

const COLORS: Record<BoxDraft["kind"], string> = {
  viewport: "#38bdf8",
  hud_se_im: "#facc15",
  hud_date: "#4ade80",
  phi_mask: "#f43f5e",
};

const DEFAULT_2X2_BOXES: BoxDraft[] = [
  { label: "top_left", kind: "viewport", x: 0.0, y: 0.04, width: 0.5, height: 0.48 },
  { label: "top_right", kind: "viewport", x: 0.5, y: 0.04, width: 0.5, height: 0.48 },
  { label: "bottom_left", kind: "viewport", x: 0.0, y: 0.52, width: 0.5, height: 0.48 },
  { label: "bottom_right", kind: "viewport", x: 0.5, y: 0.52, width: 0.5, height: 0.48 },
  { label: "global_phi_top", kind: "phi_mask", x: 0.0, y: 0.0, width: 1.0, height: 0.04 },
];

function buildViewportPayload(boxes: BoxDraft[]) {
  const defaultSeIm = { x: 0.02, y: 0.04, width: 0.35, height: 0.08 };
  const defaultDate = { x: 0.65, y: 0.04, width: 0.32, height: 0.08 };
  return boxes
    .filter((b) => b.kind === "viewport")
    .map((b, idx) => ({
      quadrant_id: ["top_left", "top_right", "bottom_left", "bottom_right"][idx] || "primary",
      viewport_rect: { x: b.x, y: b.y, width: b.width, height: b.height },
      hud_series_image_rect: defaultSeIm,
      hud_study_date_rect: defaultDate,
      phi_redaction_rects: [],
    }));
}

export function CalibrationStudio() {
  const [vendor, setVendor] = useState("Sectra / Visage / Mock PACS");
  const [monitorSelectionMode, setMonitorSelectionMode] = useState<MonitorSelectionMode>("both");
  const [activeMonitor, setActiveMonitor] = useState<MonitorTab>("monitor_1");
  const [activeKind, setActiveKind] = useState<BoxDraft["kind"]>("viewport");
  const [monitors, setMonitors] = useState<Record<MonitorTab, MonitorDraftConfig>>({
    monitor_1: {
      monitor_id: "monitor_1",
      label: "Monitor 1 — Left Diagnostic (Current)",
      layoutMode: "2x2",
      studyContextHint: "CURRENT",
      dpiScale: 1.0,
      imageUrl: null,
      boxes: DEFAULT_2X2_BOXES,
    },
    monitor_2: {
      monitor_id: "monitor_2",
      label: "Monitor 2 — Right Diagnostic (Prior / Comparison)",
      layoutMode: "2x2",
      studyContextHint: "PRIOR",
      dpiScale: 1.0,
      imageUrl: null,
      boxes: DEFAULT_2X2_BOXES,
    },
  });

  const [dragStart, setDragStart] = useState<{ x: number; y: number } | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);

  const currentMon = monitors[activeMonitor];

  const updateCurrentMonitor = (patch: Partial<MonitorDraftConfig>) => {
    setMonitors((prev) => ({
      ...prev,
      [activeMonitor]: { ...prev[activeMonitor], ...patch },
    }));
  };

  const handleFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => updateCurrentMonitor({ imageUrl: String(reader.result) });
    reader.readAsDataURL(file);
  };

  const toNorm = (e: React.MouseEvent) => {
    const rect = stageRef.current!.getBoundingClientRect();
    return {
      x: Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width)),
      y: Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height)),
    };
  };

  const handleMouseDown = (e: React.MouseEvent) => {
    setDragStart(toNorm(e));
  };

  const handleMouseUp = (e: React.MouseEvent) => {
    if (!dragStart) return;
    const end = toNorm(e);
    const x = Math.min(dragStart.x, end.x);
    const y = Math.min(dragStart.y, end.y);
    const width = Math.abs(end.x - dragStart.x);
    const height = Math.abs(end.y - dragStart.y);
    if (width > 0.02 && height > 0.02) {
      updateCurrentMonitor({
        boxes: [
          ...currentMon.boxes,
          {
            label: `${activeKind}_${currentMon.boxes.length + 1}`,
            kind: activeKind,
            x: Number(x.toFixed(4)),
            y: Number(y.toFixed(4)),
            width: Number(width.toFixed(4)),
            height: Number(height.toFixed(4)),
          },
        ],
      });
    }
    setDragStart(null);
  };

  const exportedProfile = {
    profile_id: vendor.toLowerCase().replace(/[^a-z0-9]+/g, "_") + "_" + monitorSelectionMode,
    vendor_name: vendor,
    layout_mode: monitors.monitor_1.layoutMode,
    dpi_scale: monitors.monitor_1.dpiScale,
    monitor_selection_mode: monitorSelectionMode,
    global_phi_redaction_rects: monitors.monitor_1.boxes
      .filter((b) => b.kind === "phi_mask")
      .map(({ x, y, width, height }) => ({ x, y, width, height })),
    viewports: buildViewportPayload(monitors.monitor_1.boxes),
    monitors: (["monitor_1", "monitor_2"] as MonitorTab[]).map((mid) => {
      const m = monitors[mid];
      return {
        monitor_id: m.monitor_id,
        label: m.label,
        layout_mode: m.layoutMode,
        study_context_hint: m.studyContextHint,
        dpi_scale: m.dpiScale,
        global_phi_redaction_rects: m.boxes
          .filter((b) => b.kind === "phi_mask")
          .map(({ x, y, width, height }) => ({ x, y, width, height })),
        viewports: buildViewportPayload(m.boxes),
      };
    }),
  };

  const downloadJson = () => {
    const blob = new Blob([JSON.stringify(exportedProfile, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "calibration_profile_dual_monitor.json";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-bold text-white">Dual-Monitor PACS HUD Calibration Studio</h2>
          <p className="text-xs text-slate-400">
            Calibrate Monitor 1, Monitor 2, or Both with independent normalized (0.0–1.0) coordinates &amp; per-display DPI scaling.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700">
            <Upload className="h-3.5 w-3.5" />
            Upload {activeMonitor === "monitor_1" ? "Monitor 1" : "Monitor 2"} Screenshot
            <input type="file" accept="image/*" onChange={handleFile} className="hidden" />
          </label>
          <button
            type="button"
            onClick={downloadJson}
            className="inline-flex items-center gap-1.5 rounded bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-500"
          >
            <Download className="h-3.5 w-3.5" />
            Export Dual-Monitor JSON
          </button>
        </div>
      </div>

      {/* Default Monitor Capture Mode + Per-Monitor Editor Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 bg-slate-950/70 p-2.5 text-xs">
        <div className="flex items-center gap-1.5">
          <Monitor className="h-4 w-4 text-sky-400" />
          <span className="font-semibold text-slate-300">Active Capture Mode:</span>
          {(
            [
              { id: "monitor_1", label: "Monitor 1 Only" },
              { id: "monitor_2", label: "Monitor 2 Only" },
              { id: "both", label: "Both Monitors" },
            ] as const
          ).map((opt) => (
            <button
              key={opt.id}
              type="button"
              onClick={() => setMonitorSelectionMode(opt.id)}
              className={`rounded px-2.5 py-1 font-medium transition ${
                monitorSelectionMode === opt.id
                  ? "bg-sky-600 text-white"
                  : "border border-slate-700 bg-slate-900 text-slate-400 hover:text-slate-200"
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1 rounded-md border border-slate-800 bg-slate-900 p-0.5">
          {(["monitor_1", "monitor_2"] as MonitorTab[]).map((mid) => (
            <button
              key={mid}
              type="button"
              onClick={() => setActiveMonitor(mid)}
              className={`rounded px-2.5 py-1 font-semibold transition ${
                activeMonitor === mid ? "bg-slate-800 text-sky-300" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Editing: {mid === "monitor_1" ? "Monitor 1 (Left)" : "Monitor 2 (Right)"}
            </button>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 text-xs">
        <input
          value={vendor}
          onChange={(e) => setVendor(e.target.value)}
          className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-100"
          placeholder="PACS Vendor Name"
        />
        <select
          value={currentMon.layoutMode}
          onChange={(e) => updateCurrentMonitor({ layoutMode: e.target.value as "2x2" | "1x2" | "1x1" })}
          className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-100"
        >
          <option value="2x2">2×2 Grid</option>
          <option value="1x2">1×2 Split</option>
          <option value="1x1">1×1 Single</option>
        </select>
        <select
          value={currentMon.studyContextHint}
          onChange={(e) =>
            updateCurrentMonitor({ studyContextHint: e.target.value as "CURRENT" | "PRIOR" | "UNKNOWN" })
          }
          className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-100"
        >
          <option value="CURRENT">Role: Current Exam</option>
          <option value="PRIOR">Role: Prior Comparison</option>
          <option value="UNKNOWN">Role: Auto-Detect HUD</option>
        </select>
        {(["viewport", "hud_se_im", "hud_date", "phi_mask"] as const).map((kind) => (
          <button
            key={kind}
            type="button"
            onClick={() => setActiveKind(kind)}
            className={`rounded border px-2.5 py-1 font-medium ${
              activeKind === kind
                ? "border-white bg-slate-800 text-white"
                : "border-slate-700 bg-slate-950 text-slate-400"
            }`}
          >
            Draw: {kind}
          </button>
        ))}
        <button
          type="button"
          onClick={() => updateCurrentMonitor({ boxes: [] })}
          className="rounded border border-rose-500/40 px-2.5 py-1 text-rose-300 hover:bg-rose-500/10"
        >
          Clear {activeMonitor === "monitor_1" ? "Mon 1" : "Mon 2"} Boxes
        </button>
      </div>

      <div
        ref={stageRef}
        onMouseDown={handleMouseDown}
        onMouseUp={handleMouseUp}
        className="relative aspect-[16/10] w-full cursor-crosshair overflow-hidden rounded-lg border border-slate-700 bg-black select-none"
      >
        {currentMon.imageUrl ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={currentMon.imageUrl}
            alt={`${currentMon.label} PACS Reference`}
            className="h-full w-full object-fill pointer-events-none"
          />
        ) : (
          <div className="flex h-full flex-col items-center justify-center gap-1 text-xs text-slate-500">
            <span className="font-semibold text-slate-300">{currentMon.label}</span>
            <span>Drag anywhere to define normalized boxes (or upload a de-identified screenshot for this monitor)</span>
          </div>
        )}
        {currentMon.boxes.map((b, i) => (
          <div
            key={`${b.label}-${i}`}
            style={{
              left: `${b.x * 100}%`,
              top: `${b.y * 100}%`,
              width: `${b.width * 100}%`,
              height: `${b.height * 100}%`,
              borderColor: COLORS[b.kind],
            }}
            className="pointer-events-none absolute border-2 bg-white/5"
          >
            <span
              style={{ backgroundColor: COLORS[b.kind] }}
              className="px-1 text-[10px] font-bold text-slate-950"
            >
              {b.label}
            </span>
          </div>
        ))}
      </div>

      <pre className="max-h-48 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-3 text-[11px] text-slate-300">
        {JSON.stringify(exportedProfile, null, 2)}
      </pre>
    </div>
  );
}
