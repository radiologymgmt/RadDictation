"use client";

import React, { useRef, useState } from "react";
import { Download, Upload } from "lucide-react";

interface BoxDraft {
  label: string;
  kind: "viewport" | "hud_se_im" | "hud_date" | "phi_mask";
  x: number;
  y: number;
  width: number;
  height: number;
}

const COLORS: Record<BoxDraft["kind"], string> = {
  viewport: "#38bdf8",
  hud_se_im: "#facc15",
  hud_date: "#4ade80",
  phi_mask: "#f43f5e",
};

export function CalibrationStudio() {
  const [imageUrl, setImageUrl] = useState<string | null>(null);
  const [vendor, setVendor] = useState("Sectra / Visage / Mock PACS");
  const [layoutMode, setLayoutMode] = useState<"2x2" | "1x2" | "1x1">("2x2");
  const [activeKind, setActiveKind] = useState<BoxDraft["kind"]>("viewport");
  const [boxes, setBoxes] = useState<BoxDraft[]>([
    { label: "top_left", kind: "viewport", x: 0.0, y: 0.04, width: 0.5, height: 0.48 },
    { label: "top_right", kind: "viewport", x: 0.5, y: 0.04, width: 0.5, height: 0.48 },
    { label: "bottom_left", kind: "viewport", x: 0.0, y: 0.52, width: 0.5, height: 0.48 },
    { label: "bottom_right", kind: "viewport", x: 0.5, y: 0.52, width: 0.5, height: 0.48 },
    { label: "global_phi_top", kind: "phi_mask", x: 0.0, y: 0.0, width: 1.0, height: 0.04 },
  ]);
  const [dragStart, setDragStart] = useState<{ x: number; y: number } | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);

  const handleFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => setImageUrl(String(reader.result));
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
      setBoxes((prev) => [
        ...prev,
        {
          label: `${activeKind}_${prev.length + 1}`,
          kind: activeKind,
          x: Number(x.toFixed(4)),
          y: Number(y.toFixed(4)),
          width: Number(width.toFixed(4)),
          height: Number(height.toFixed(4)),
        },
      ]);
    }
    setDragStart(null);
  };

  const exportedProfile = {
    profile_id: vendor.toLowerCase().replace(/[^a-z0-9]+/g, "_") + "_" + layoutMode,
    vendor_name: vendor,
    layout_mode: layoutMode,
    dpi_scale: 1.0,
    coordinate_space: "window_relative_normalized_0_to_1",
    global_phi_redaction_rects: boxes
      .filter((b) => b.kind === "phi_mask")
      .map(({ x, y, width, height }) => ({ x, y, width, height })),
    viewports: boxes
      .filter((b) => b.kind === "viewport")
      .map((b, idx) => ({
        quadrant_id: ["top_left", "top_right", "bottom_left", "bottom_right"][idx] || "primary",
        viewport_rect: { x: b.x, y: b.y, width: b.width, height: b.height },
      })),
  };

  const downloadJson = () => {
    const blob = new Blob([JSON.stringify(exportedProfile, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "calibration_profile.json";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-bold text-white">Visual PACS HUD Calibration Studio</h2>
          <p className="text-xs text-slate-400">
            Draw window-relative normalized (0.0–1.0) boxes so profiles remain DPI- and resolution-independent.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700">
            <Upload className="h-3.5 w-3.5" />
            Upload PACS Screenshot
            <input type="file" accept="image/*" onChange={handleFile} className="hidden" />
          </label>
          <button
            type="button"
            onClick={downloadJson}
            className="inline-flex items-center gap-1.5 rounded bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-500"
          >
            <Download className="h-3.5 w-3.5" />
            Export calibration_profile.json
          </button>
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
          value={layoutMode}
          onChange={(e) => setLayoutMode(e.target.value as "2x2" | "1x2" | "1x1")}
          className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-100"
        >
          <option value="2x2">2×2 Grid</option>
          <option value="1x2">1×2 Split</option>
          <option value="1x1">1×1 Single</option>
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
          onClick={() => setBoxes([])}
          className="rounded border border-rose-500/40 px-2.5 py-1 text-rose-300 hover:bg-rose-500/10"
        >
          Clear Boxes
        </button>
      </div>

      <div
        ref={stageRef}
        onMouseDown={handleMouseDown}
        onMouseUp={handleMouseUp}
        className="relative aspect-[16/10] w-full cursor-crosshair overflow-hidden rounded-lg border border-slate-700 bg-black select-none"
      >
        {imageUrl ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={imageUrl} alt="PACS Calibration Reference" className="h-full w-full object-fill pointer-events-none" />
        ) : (
          <div className="flex h-full items-center justify-center text-xs text-slate-500">
            Drag anywhere to define normalized boxes (or upload a de-identified PACS screenshot)
          </div>
        )}
        {boxes.map((b, i) => (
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
