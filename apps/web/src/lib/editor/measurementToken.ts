/**
 * Custom TipTap atomic inline MeasurementTokenNode & QAWarningMark.
 *
 * Preserves structured provenance ({ markingId, priorId, rawOcr, canonicalMm, series, image, quadrant })
 * inside the rich-text report rather than fragile regex-parsed plain strings.
 */

import { Mark, Node, mergeAttributes } from "@tiptap/core";

export interface MeasurementTokenAttrs {
  tokenId: string;
  markingId: string;
  priorId: string | null;
  rawOcr: string;
  canonicalMm: number | null;
  displayText: string;
  series: number | null;
  image: number | null;
  quadrant: string;
  citationText: string;
  deltaSummary: string | null;
  qaStatus: "clean" | "warning" | "soft_notice" | "resolved";
}

export const MeasurementTokenNode = Node.create({
  name: "measurementToken",
  group: "inline",
  inline: true,
  atom: true,

  addAttributes() {
    return {
      tokenId: { default: "" },
      markingId: { default: "" },
      priorId: { default: null },
      rawOcr: { default: "" },
      canonicalMm: { default: null },
      displayText: { default: "" },
      series: { default: null },
      image: { default: null },
      quadrant: { default: "top_left" },
      citationText: { default: "" },
      deltaSummary: { default: null },
      qaStatus: { default: "clean" },
    };
  },

  parseHTML() {
    return [{ tag: 'span[data-measurement-token="true"]' }];
  },

  renderHTML({ HTMLAttributes }) {
    const qaStatus = String(HTMLAttributes.qaStatus || "clean");
    const colorClasses =
      qaStatus === "warning"
        ? "bg-amber-500/20 text-amber-200 border-amber-400/60"
        : qaStatus === "soft_notice"
          ? "bg-sky-500/20 text-sky-200 border-sky-400/60"
          : "bg-emerald-500/20 text-emerald-200 border-emerald-400/50";

    const provenance = [
      `Raw OCR: ${HTMLAttributes.rawOcr}`,
      HTMLAttributes.series ? `Se ${HTMLAttributes.series}` : null,
      HTMLAttributes.image ? `Im ${HTMLAttributes.image}` : null,
      `Quadrant: ${HTMLAttributes.quadrant}`,
      HTMLAttributes.deltaSummary ? `Prior: ${HTMLAttributes.deltaSummary}` : null,
    ]
      .filter(Boolean)
      .join(" | ");

    const text = HTMLAttributes.deltaSummary
      ? `${HTMLAttributes.displayText} ${HTMLAttributes.deltaSummary}`
      : HTMLAttributes.citationText
        ? `${HTMLAttributes.displayText} (${HTMLAttributes.citationText})`
        : String(HTMLAttributes.displayText);

    return [
      "span",
      mergeAttributes(HTMLAttributes, {
        "data-measurement-token": "true",
        title: provenance,
        class: `inline-flex items-center gap-1 rounded border px-1.5 py-0.5 mx-0.5 text-xs font-mono cursor-pointer select-none ${colorClasses}`,
      }),
      text,
    ];
  },
});

export const QAWarningMark = Mark.create({
  name: "qaWarningMark",

  addAttributes() {
    return {
      flagId: { default: "" },
      severity: { default: "warning" },
      message: { default: "" },
    };
  },

  parseHTML() {
    return [{ tag: 'span[data-qa-warning="true"]' }];
  },

  renderHTML({ HTMLAttributes }) {
    const isSoft = HTMLAttributes.severity === "soft_notice";
    return [
      "span",
      mergeAttributes(HTMLAttributes, {
        "data-qa-warning": "true",
        title: String(HTMLAttributes.message || ""),
        class: isSoft
          ? "underline decoration-wavy decoration-sky-400 bg-sky-500/10 px-0.5 rounded"
          : "underline decoration-wavy decoration-amber-400 bg-amber-500/15 px-0.5 rounded",
      }),
      0,
    ];
  },
});
