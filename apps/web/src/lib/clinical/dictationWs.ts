import type {
  ClinicalVoiceMacro,
  CriticalCommunicationLog,
  DeltaOp,
  ExamScheduleItem,
  PatientContext,
  SessionSyncPayload,
  StyleProfile,
} from "./types";

export interface DictationWsOptions {
  sessionId: string;
  templateId: string;
  styleProfile: StyleProfile;
  onConnectionChange: (connected: boolean) => void;
  onError: (msg: string) => void;
  onStateSync: (payload: SessionSyncPayload) => void;
}

export class DictationWsClient {
  private ws: WebSocket | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private disposed = false;
  private reconnectAttempts = 0;

  constructor(private readonly opts: DictationWsOptions) {}

  private resolveUrl(): string {
    const explicit = process.env.NEXT_PUBLIC_DICTATION_WS_URL;
    if (explicit) return explicit;
    if (typeof window === "undefined") return "ws://127.0.0.1:8000/ws/dictation";
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${proto}//${window.location.host}/ws/dictation`;
  }

  connect(): void {
    if (this.disposed) return;
    try {
      const ws = new WebSocket(this.resolveUrl());
      ws.binaryType = "arraybuffer";
      this.ws = ws;

      ws.onopen = () => {
        this.reconnectAttempts = 0;
        this.opts.onConnectionChange(true);
        this.sendJson({
          type: "init_session",
          sessionId: this.opts.sessionId,
          templateId: this.opts.templateId,
          styleProfile: this.opts.styleProfile,
        });
      };

      ws.onmessage = (ev) => {
        try {
          const parsed = JSON.parse(String(ev.data));
          if (parsed.type === "state_sync") {
            this.opts.onStateSync(parsed as SessionSyncPayload);
          } else if (parsed.type === "error") {
            this.opts.onError(String(parsed.message || "Dictation error"));
          }
        } catch {
          // ignore non-JSON frames
        }
      };

      ws.onclose = () => {
        this.opts.onConnectionChange(false);
        if (!this.disposed && this.reconnectAttempts < 6) {
          this.reconnectAttempts += 1;
          const delayMs = Math.min(15000, 1500 * Math.pow(2, this.reconnectAttempts - 1));
          this.reconnectTimer = setTimeout(() => this.connect(), delayMs);
        }
      };

      ws.onerror = () => {
        this.opts.onConnectionChange(false);
      };
    } catch {
      this.opts.onConnectionChange(false);
    }
  }

  private sendJson(payload: Record<string, unknown>): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(payload));
    }
  }

  sendBinaryPcmFrame(pcm16: Int16Array, seq: number): void {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return;
    const buf = new ArrayBuffer(4 + pcm16.byteLength);
    new DataView(buf).setUint32(0, seq, true);
    new Int16Array(buf, 4).set(pcm16);
    this.ws.send(buf);
  }

  clearAudioBuffer(): void {
    this.sendJson({ type: "clear_audio_buffer" });
  }

  commitAudioUtterance(utteranceId: string, vadMs: number): void {
    this.sendJson({ type: "commit_audio", utteranceId, vadMs });
  }

  sendTextUtterance(text: string, source: "text_input" | "sample_case"): void {
    this.sendJson({ type: "utterance_text", text, source });
  }

  undoLast(): void {
    this.sendJson({ type: "undo_last" });
  }

  resetSession(templateId: string): void {
    this.sendJson({ type: "reset_session", templateId });
  }

  applyRemappedTemplate(templateId: string, ops: DeltaOp[]): void {
    this.sendJson({ type: "apply_remapped_template", templateId, ops });
  }

  updateFieldManual(fieldId: string, text: string): void {
    this.sendJson({ type: "update_field_manual", fieldId, text });
  }

  resolveSafetyFlag(flagId: string, action: "confirm" | "swap_side" | "dismiss"): void {
    this.sendJson({ type: "resolve_flag", flagId, action });
  }

  draftImpression(): void {
    this.sendJson({ type: "draft_impression" });
  }

  applyDraftedImpression(text: string): void {
    this.sendJson({ type: "apply_drafted_impression", text });
  }

  dismissDraftedImpression(): void {
    this.sendJson({ type: "dismiss_drafted_impression" });
  }

  insertGuidelineFollowup(guidelineId: string): void {
    this.sendJson({ type: "insert_guideline", guidelineId });
  }

  logCriticalCommunication(communicatedTo: string, method: CriticalCommunicationLog["method"]): void {
    this.sendJson({ type: "log_critical_comm", communicatedTo, method });
  }

  applyMacro(macroId: string): void {
    this.sendJson({ type: "apply_macro", macroId });
  }

  addCustomMacro(macro: ClinicalVoiceMacro): void {
    this.sendJson({ type: "add_custom_macro", macro });
  }

  comparePriorLesion(lesionId?: string): void {
    this.sendJson({ type: "compare_prior_lesion", lesionId });
  }

  updatePatientContext(patch: Partial<PatientContext>): void {
    this.sendJson({ type: "update_patient_context", patch });
  }

  selectScheduleExam(exam: ExamScheduleItem): void {
    this.sendJson({ type: "select_schedule_exam", exam });
  }

  updateStyleProfile(styleProfile: StyleProfile): void {
    this.sendJson({ type: "update_style_profile", styleProfile });
  }

  updateActiveMonitors(activeMonitors: string[]): void {
    this.sendJson({ type: "update_active_monitors", activeMonitors });
  }

  ingestUsTable(rawText: string, source: "ge_logiq_e10_ocr" | "tech_worksheet" = "ge_logiq_e10_ocr", ocrLatencyMs = 0): void {
    this.sendJson({ type: "ingest_us_table", rawText, source, ocrLatencyMs });
  }

  resolveUsDiscrepancy(flagId: string): void {
    this.sendJson({ type: "resolve_us_discrepancy", flagId });
  }

  ingestPriorHeaders(opts: {
    headers: Array<{ exam_name: string; date_of_service: string; modality?: string; monitor_id?: string; patient_hash?: string }>;
    currentStudyDate?: string;
    currentExamName?: string;
    primaryPatientHash?: string;
  }): void {
    this.sendJson({
      type: "ingest_prior_headers",
      headers: opts.headers,
      currentStudyDate: opts.currentStudyDate,
      currentExamName: opts.currentExamName,
      primaryPatientHash: opts.primaryPatientHash,
    });
  }

  togglePriorComparison(comparisonId: string, included: boolean): void {
    this.sendJson({ type: "toggle_prior_comparison", comparisonId, included });
  }

  dispose(): void {
    this.disposed = true;
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
  }
}
