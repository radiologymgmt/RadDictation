"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, FileCheck2, ShieldAlert, Upload } from "lucide-react";
import { apiFetch, type PriorMarkingDto } from "@/lib/api";
import {
  redactImageBannersClientSide,
  scrubDicomClientSide,
  type DicomScrubReport,
} from "@/lib/deid/dicomScrubber";

export default function AdminDatasetsPage() {
  const [priors, setPriors] = useState<PriorMarkingDto[]>([]);
  const [studyId, setStudyId] = useState("prior_ct_cap_uploaded_01");
  const [scrubReport, setScrubReport] = useState<DicomScrubReport | null>(null);
  const [redactedImageUrl, setRedactedImageUrl] = useState<string | null>(null);
  const [stagedDicomB64, setStagedDicomB64] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string>("");

  const loadPriors = useCallback(async () => {
    try {
      const items = await apiFetch<PriorMarkingDto[]>("/api/v1/priors");
      setPriors(items);
    } catch {
      // Offline safe
    }
  }, []);

  useEffect(() => {
    loadPriors();
  }, [loadPriors]);

  const handleFileSelected = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setScrubReport(null);
    setRedactedImageUrl(null);
    setStagedDicomB64(null);

    if (file.name.toLowerCase().endsWith(".dcm")) {
      const buf = new Uint8Array(await file.arrayBuffer());
      const { scrubbedBytes, report } = scrubDicomClientSide(buf);
      setScrubReport(report);
      let binary = "";
      for (let i = 0; i < scrubbedBytes.length; i++) binary += String.fromCharCode(scrubbedBytes[i]);
      setStagedDicomB64(btoa(binary));
      setStatusMsg("Client-side DICOM PS3.15 de-identification complete. Review report before upload.");
    } else if (file.type.startsWith("image/")) {
      const reader = new FileReader();
      reader.onload = async () => {
        const redacted = await redactImageBannersClientSide(String(reader.result));
        setRedactedImageUrl(redacted);
        setStatusMsg("Client-side pixel PHI banners redacted in browser Canvas. Confirm preview before upload.");
      };
      reader.readAsDataURL(file);
    }
  };

  const handleUploadScrubbedDicom = async () => {
    if (!stagedDicomB64) return;
    const res = await apiFetch<{ mode: string; records: PriorMarkingDto[] }>("/api/v1/priors/ingest/dicom", {
      method: "POST",
      body: JSON.stringify({ study_id: studyId, modality: "CT_CAP", dicom_b64: stagedDicomB64 }),
    });
    setStatusMsg(`Ingested ${res.records.length} deterministic DICOM SR/GSPS markings (${res.mode}).`);
    setStagedDicomB64(null);
    await loadPriors();
  };

  const handleExtractRedactedImage = async () => {
    if (!redactedImageUrl) return;
    const base64 = redactedImageUrl.split(",")[1] || "";
    const res = await apiFetch<{ mode: string; reason: string; records: PriorMarkingDto[] }>(
      "/api/v1/priors/extract/flattened-image",
      {
        method: "POST",
        body: JSON.stringify({ study_id: studyId, image_b64: base64, mime_type: "image/png" }),
      }
    );
    setStatusMsg(`Extraction result: ${res.mode} (${res.reason}) — ${res.records.length} marking(s) queued for human verification.`);
    await loadPriors();
  };

  const handleVerifyPrior = async (p: PriorMarkingDto) => {
    await apiFetch(`/api/v1/priors/${p.study_id}/${p.prior_marking_id}/verify`, {
      method: "POST",
      body: JSON.stringify({ anatomy_section: p.anatomy_section || "lungs_airways" }),
    });
    await loadPriors();
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div>
        <h1 className="text-xl font-bold text-white">Prior Dataset Uploader, Client-Side De-ID &amp; Verification Inspector</h1>
        <p className="text-xs text-slate-400">
          All DICOM PS3.15 header scrubbing and pixel-banner redaction run strictly in-browser <strong>before upload</strong>.
          AI-extracted markings cannot be linked in clinical reports until human-verified below.
        </p>
      </div>

      {/* Upload + Client-Side De-ID Preview */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <input
            value={studyId}
            onChange={(e) => setStudyId(e.target.value)}
            className="rounded border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-white"
            placeholder="De-ID Study ID"
          />
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded bg-sky-600 px-3 py-1.5 font-semibold text-white hover:bg-sky-500">
            <Upload className="h-3.5 w-3.5" />
            Select DICOM SR/GSPS (.dcm) or Prior Key Image (.png/.jpg)
            <input type="file" accept=".dcm,image/png,image/jpeg" onChange={handleFileSelected} className="hidden" />
          </label>
        </div>

        {scrubReport && (
          <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-200 space-y-2">
            <div className="font-semibold">
              Pre-Upload DICOM PS3.15 Scrubbing Report ({scrubReport.scrubbedByteLength} bytes ready):
            </div>
            <div>Redacted Tags: {scrubReport.tagsRedacted.join(", ") || "None detected"}</div>
            <div>
              Private Odd-Group Tags Cleared: {scrubReport.privateTagsCleared} · UIDs Remapped: {scrubReport.uidRemappings}
            </div>
            <button
              type="button"
              onClick={handleUploadScrubbedDicom}
              className="rounded bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-500"
            >
              Confirm &amp; Upload De-Identified DICOM ($0.00 Deterministic Parse)
            </button>
          </div>
        )}

        {redactedImageUrl && (
          <div className="grid gap-4 md:grid-cols-2 items-center rounded-lg border border-amber-500/40 bg-slate-950 p-3">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={redactedImageUrl} alt="Redacted Prior Preview" className="max-h-60 rounded border border-slate-800" />
            <div className="space-y-2 text-xs">
              <div className="font-semibold text-amber-300">Mandatory Visual Redaction Confirmation</div>
              <p className="text-slate-400">
                Verify top patient banners are completely blacked out before sending to Vertex AI fallback (requires Global AI toggle ON).
              </p>
              <button
                type="button"
                onClick={handleExtractRedactedImage}
                className="rounded bg-sky-600 px-3 py-1.5 font-semibold text-white hover:bg-sky-500"
              >
                Upload Redacted Image &amp; Extract Markings
              </button>
            </div>
          </div>
        )}

        {statusMsg && <p className="text-xs text-sky-300">{statusMsg}</p>}
      </div>

      {/* Side-by-Side Extraction Verification Inspector */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-bold text-white">Prior Markings Extraction &amp; Human Verification Inspector</h2>
          <span className="text-xs text-slate-400">{priors.length} indexed markings</span>
        </div>

        <div className="space-y-2">
          {priors.map((p) => (
            <div
              key={p.prior_marking_id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs"
            >
              <div className="space-y-0.5">
                <div className="flex items-center gap-2">
                  <span className="font-mono font-bold text-cyan-300">{p.measurement.raw_text}</span>
                  <span className="font-semibold text-white">{p.user_label || p.anatomy_section || "Marking"}</span>
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                    {p.extraction_method}
                  </span>
                </div>
                <div className="text-[11px] text-slate-400">
                  Study: {p.study_id} ({p.study_date}) · Se {p.series_number ?? "?"}, Im {p.image_number ?? "?"}
                </div>
              </div>

              {p.verified ? (
                <span className="inline-flex items-center gap-1 rounded bg-emerald-500/15 px-2.5 py-1 text-[11px] font-semibold text-emerald-300">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Verified by {p.verified_by}
                </span>
              ) : (
                <div className="flex items-center gap-2">
                  <span className="inline-flex items-center gap-1 text-[11px] text-amber-300">
                    <ShieldAlert className="h-3.5 w-3.5" />
                    Blocked from clinical linking
                  </span>
                  <button
                    type="button"
                    onClick={() => handleVerifyPrior(p)}
                    className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 font-semibold text-white hover:bg-emerald-500"
                  >
                    <FileCheck2 className="h-3.5 w-3.5" />
                    Verify &amp; Approve
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
