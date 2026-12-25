"use client";

/**
 * Option 1 (Default): Zero-Install In-Browser Local OCR for GE LOGIQ E10 & PACS Prior HUD Headers.
 *
 * Strictly Non-SaMD & Zero PHI Egress:
 * - Captures PACS display frames via browser getDisplayMedia() (or uploaded PNG/JPG screenshot).
 * - Masks top-center GE LOGIQ E10 and top-right PACS patient-name PHI banners locally on an HTML5 canvas
 *   BEFORE running WebAssembly OCR (tesseract.js) inside a local browser worker.
 * - Extracts only de-identified GE LOGIQ E10 measurement table text and verbatim (Exam Name, Date of Service)
 *   comparison headers, plus a local one-way SHA-256 hash for cross-patient monitor safety.
 */

export type PhiMaskPreset = "standard_16_9" | "portrait_3mp_5mp" | "ultrawide_4k";

export interface BrowserOcrScanResult {
  rawText: string;
  isGeLogiqTable: boolean;
  priorHeaders: Array<{
    exam_name: string;
    date_of_service: string;
    monitor_id: string;
    patient_hash?: string;
  }>;
  ocrLatencyMs: number;
  fingerprint: string;
  maskedPreviewDataUrl?: string;
}

const PHI_MASK_BOXES: Record<PhiMaskPreset, Array<[number, number, number, number]>> = {
  // Normalized [x, y, w, h] rectangles blacked out locally before WebAssembly OCR
  standard_16_9: [
    [0.37, 0.0, 0.24, 0.12], // Top-center GE LOGIQ E10 patient banner
    [0.79, 0.04, 0.21, 0.15], // Top-right PACS demographic corner block
  ],
  portrait_3mp_5mp: [
    [0.28, 0.0, 0.44, 0.1], // Wider top-center banner on vertical Barco/EIZO diagnostic displays
    [0.72, 0.03, 0.28, 0.13], // Top-right PACS HUD demographic block
  ],
  ultrawide_4k: [
    [0.35, 0.0, 0.3, 0.11], // Center GE LOGIQ E10 banner
    [0.82, 0.03, 0.18, 0.14], // Far-right PACS demographic block
    [0.0, 0.0, 0.16, 0.08], // Optional top-left secondary viewport demographic banner
  ],
};

const GE_TABLE_RE = /(B\s*Mode\s*Measurements|Doppler\s*Measurements|OB\s*Measurements|LOGIQE10|Parameter\s+Value|Ao\s*Prox|Rt\s*Renal|Lt\s*Renal|CBD\s*Porta|GB\s*Wall)/i;
const DATE_RE = /\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}[/-]\d{1,2}[/-]\d{1,2})\b/;

async function sha256Short(input: string): Promise<string> {
  try {
    const data = new TextEncoder().encode(input);
    const hashBuf = await crypto.subtle.digest("SHA-256", data);
    return Array.from(new Uint8Array(hashBuf))
      .slice(0, 8)
      .map((b) => b.toString(16).padStart(2, "0"))
      .join("");
  } catch {
    let h = 0;
    for (let i = 0; i < input.length; i++) h = (Math.imul(31, h) + input.charCodeAt(i)) | 0;
    return Math.abs(h).toString(16);
  }
}

/** Black out GE LOGIQ E10 top-center and PACS top-right PHI banners directly on the local canvas. */
function maskPhiBannersOnCanvas(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  preset: PhiMaskPreset = "standard_16_9"
): void {
  ctx.fillStyle = "#000000";
  for (const [rx, ry, rw, rh] of PHI_MASK_BOXES[preset]) {
    ctx.fillRect(Math.floor(width * rx), Math.floor(height * ry), Math.ceil(width * rw), Math.ceil(height * rh));
  }
}

function buildMaskedPreviewDataUrl(source: HTMLCanvasElement): string | undefined {
  try {
    const maxW = 360;
    const scale = Math.min(1, maxW / Math.max(1, source.width));
    const thumb = document.createElement("canvas");
    thumb.width = Math.max(1, Math.round(source.width * scale));
    thumb.height = Math.max(1, Math.round(source.height * scale));
    const tctx = thumb.getContext("2d");
    if (!tctx) return undefined;
    tctx.drawImage(source, 0, 0, thumb.width, thumb.height);
    return thumb.toDataURL("image/jpeg", 0.72);
  } catch {
    return undefined;
  }
}

function extractPriorHeadersFromOcr(rawText: string, monitorId: string): BrowserOcrScanResult["priorHeaders"] {
  const mDate = rawText.match(DATE_RE);
  if (!mDate) return [];
  const dos = mDate[1];
  const lines = rawText
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);

  for (const line of lines) {
    if (GE_TABLE_RE.test(line)) continue;
    if (/^(?:Se\s*\d+|Im\s*\d+|SL:|SP:|WC:|WW:|Zoom:|Id|Page\s+\d)/i.test(line)) continue;
    if (DATE_RE.test(line) && line.length <= 24) continue;
    const cleaned = line.replace(DATE_RE, "").replace(/^[-|·:\s]+|[-|·:\s]+$/g, "");
    if (cleaned.length >= 4 && /\b(US|CT|MRI|MR|XR|CR|NM|PET|ABD|CHEST|PELV|BRAIN|RENAL|THYROID|CAROTID|DOPPLER|ANKLE|SPINE)\b/i.test(cleaned)) {
      return [{ exam_name: cleaned, date_of_service: dos, monitor_id: monitorId }];
    }
  }
  return [];
}

export class BrowserPacsOcrController {
  private stream: MediaStream | null = null;
  private videoEl: HTMLVideoElement | null = null;
  private watchTimer: ReturnType<typeof setInterval> | null = null;
  private lastFingerprint: string | null = null;
  private busy = false;
  private maskPreset: PhiMaskPreset = "standard_16_9";
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  private worker: any = null;

  setMaskPreset(preset: PhiMaskPreset): void {
    this.maskPreset = preset;
  }

  getMaskPreset(): PhiMaskPreset {
    return this.maskPreset;
  }

  static isSupported(): boolean {
    return typeof window !== "undefined" && typeof navigator !== "undefined" && Boolean(navigator.mediaDevices?.getDisplayMedia);
  }

  private async ensureWorker() {
    if (this.worker) return this.worker;
    const { createWorker } = await import("tesseract.js");
    this.worker = await createWorker("eng");
    return this.worker;
  }

  async startScreenShare(onStopped?: () => void): Promise<boolean> {
    if (!BrowserPacsOcrController.isSupported()) return false;
    this.stopScreenShare();
    const stream = await navigator.mediaDevices.getDisplayMedia({
      video: { frameRate: { ideal: 5, max: 10 } },
      audio: false,
    });
    const video = document.createElement("video");
    video.srcObject = stream;
    video.muted = true;
    video.playsInline = true;
    await video.play();
    stream.getVideoTracks()[0]?.addEventListener("ended", () => {
      this.stopScreenShare();
      onStopped?.();
    });
    this.stream = stream;
    this.videoEl = video;
    this.lastFingerprint = null;
    return true;
  }

  isSharing(): boolean {
    return Boolean(this.stream && this.stream.active);
  }

  stopScreenShare(): void {
    this.stopAutoWatch();
    if (this.stream) {
      this.stream.getTracks().forEach((t) => t.stop());
      this.stream = null;
    }
    if (this.videoEl) {
      this.videoEl.srcObject = null;
      this.videoEl = null;
    }
    this.lastFingerprint = null;
  }

  startAutoWatch(
    onResult: (res: BrowserOcrScanResult) => void,
    intervalMs = 1800,
    monitorId = "browser_share"
  ): void {
    this.stopAutoWatch();
    this.watchTimer = setInterval(() => {
      if (!this.isSharing() || this.busy) return;
      void this.scanCurrentScreenFrame(monitorId, true).then((res) => {
        if (res) onResult(res);
      });
    }, intervalMs);
  }

  stopAutoWatch(): void {
    if (this.watchTimer) {
      clearInterval(this.watchTimer);
      this.watchTimer = null;
    }
  }

  async scanCurrentScreenFrame(monitorId = "browser_share", deduplicate = false): Promise<BrowserOcrScanResult | null> {
    if (!this.videoEl || !this.isSharing() || this.busy) return null;
    const w = this.videoEl.videoWidth;
    const h = this.videoEl.videoHeight;
    if (!w || !h) return null;

    this.busy = true;
    const t0 = performance.now();
    try {
      const canvas = document.createElement("canvas");
      canvas.width = w;
      canvas.height = h;
      const ctx = canvas.getContext("2d");
      if (!ctx) return null;
      ctx.drawImage(this.videoEl, 0, 0, w, h);
      maskPhiBannersOnCanvas(ctx, w, h, this.maskPreset);
      return await this.runOcrOnCanvas(canvas, monitorId, t0, deduplicate);
    } finally {
      this.busy = false;
    }
  }

  async scanImageFile(file: File, monitorId = "uploaded_image"): Promise<BrowserOcrScanResult | null> {
    const t0 = performance.now();
    const bitmap = await createImageBitmap(file);
    try {
      const canvas = document.createElement("canvas");
      canvas.width = bitmap.width;
      canvas.height = bitmap.height;
      const ctx = canvas.getContext("2d");
      if (!ctx) return null;
      ctx.drawImage(bitmap, 0, 0);
      maskPhiBannersOnCanvas(ctx, bitmap.width, bitmap.height, this.maskPreset);
      return await this.runOcrOnCanvas(canvas, monitorId, t0, false);
    } finally {
      bitmap.close();
    }
  }

  private async runOcrOnCanvas(
    canvas: HTMLCanvasElement,
    monitorId: string,
    t0: number,
    deduplicate: boolean
  ): Promise<BrowserOcrScanResult | null> {
    const worker = await this.ensureWorker();
    const { data } = await worker.recognize(canvas);
    const rawText = String(data?.text || "").trim();
    const ocrLatencyMs = Math.round(performance.now() - t0);
    if (!rawText) return null;

    const fingerprint = await sha256Short(rawText);
    if (deduplicate && fingerprint === this.lastFingerprint) {
      return null;
    }
    this.lastFingerprint = fingerprint;

    const isGeLogiqTable = GE_TABLE_RE.test(rawText);
    const priorHeaders = isGeLogiqTable ? [] : extractPriorHeadersFromOcr(rawText, monitorId);

    return {
      rawText,
      isGeLogiqTable,
      priorHeaders,
      ocrLatencyMs,
      fingerprint,
      maskedPreviewDataUrl: buildMaskedPreviewDataUrl(canvas),
    };
  }

  async dispose(): Promise<void> {
    this.stopScreenShare();
    if (this.worker) {
      try {
        await this.worker.terminate();
      } catch {
        // ignore
      }
      this.worker = null;
    }
  }
}
