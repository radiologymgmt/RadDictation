"use client";

import React from "react";
import { ArrowRight, X } from "lucide-react";
import type { ClinicalTemplate, DeltaOp } from "@/lib/clinical/types";

interface TemplateSwitchModalProps {
  isOpen: boolean;
  isLoading: boolean;
  sourceTemplate: ClinicalTemplate;
  targetTemplate: ClinicalTemplate | null;
  remappedOps: DeltaOp[];
  latencyMs: number;
  onConfirm: () => void;
  onCancel: () => void;
}

export function TemplateSwitchModal({
  isOpen,
  isLoading,
  sourceTemplate,
  targetTemplate,
  remappedOps,
  latencyMs,
  onConfirm,
  onCancel,
}: TemplateSwitchModalProps) {
  if (!isOpen || !targetTemplate) return null;

  const fieldLabelMap = new Map(targetTemplate.fields.map((f) => [f.field_id, f.label]));

  return (
    <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
      <div className="w-full max-w-2xl rounded-xl border border-slate-800 bg-slate-900 p-6 shadow-2xl">
        <div className="flex items-start justify-between gap-4 pb-4 border-b border-slate-800">
          <div>
            <h2 className="text-base font-semibold text-white">Mid-Dictation Template Carryover</h2>
            <p className="text-xs text-slate-400 mt-1 flex items-center gap-1.5">
              <span>{sourceTemplate.name}</span>
              <ArrowRight className="w-3.5 h-3.5" />
              <span className="font-medium text-sky-400">{targetTemplate.name}</span>
              {!isLoading && latencyMs > 0 && (
                <>
                  <span>·</span>
                  <span className="font-mono tabular-nums">{latencyMs} ms</span>
                </>
              )}
            </p>
          </div>
          <button
            type="button"
            onClick={onCancel}
            aria-label="Close modal"
            className="p-1.5 rounded text-slate-400 hover:text-slate-200"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="py-4 max-h-80 overflow-y-auto space-y-2.5">
          {isLoading ? (
            <div className="py-10 text-center text-xs text-slate-400">
              Re-projecting dictated abnormal findings into {targetTemplate.name}...
            </div>
          ) : remappedOps.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-400">
              No abnormal findings mapped; switching will initialize clean baseline fields.
            </div>
          ) : (
            remappedOps.map((op) => (
              <div key={op.op_id} className="rounded border border-slate-800 bg-slate-950 p-3">
                <div className="text-xs font-semibold text-sky-300">
                  {fieldLabelMap.get(op.field_id) ?? op.field_id}
                </div>
                <div className="text-xs text-slate-300 mt-1 leading-relaxed">{op.value}</div>
              </div>
            ))
          )}
        </div>

        <div className="pt-4 border-t border-slate-800 flex items-center justify-end gap-3">
          <button
            type="button"
            onClick={onCancel}
            className="px-4 py-2 rounded-md border border-slate-700 text-xs font-medium text-slate-300 hover:bg-slate-800"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={isLoading}
            onClick={onConfirm}
            className="px-4 py-2 rounded-md bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-xs font-semibold text-white"
          >
            Apply Carryover Fields
          </button>
        </div>
      </div>
    </div>
  );
}
