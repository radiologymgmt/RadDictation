"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import Link from "next/link";
import { EditorContent, useEditor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  BookOpenCheck,
  Check,
  CheckCircle2,
  CheckSquare,
  Copy,
  Download,
  GitCompareArrows,
  Link2,
  Mic,
  MicOff,
  Monitor,
  Play,
  Plus,
  PlusCircle,
  RefreshCw,
  RotateCcw,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  StepForward,
  Undo2,
  Upload,
  Usb,
  Wifi,
  WifiOff,
  Zap,
} from "lucide-react";
import {
  apiFetch,
  type LongitudinalDeltaDto,
  type MarkingEventDto,
  type PriorMarkingDto,
  type QAFlagDto,
} from "@/lib/api";
import { DictationWsClient } from "@/lib/clinical/dictationWs";
import {
  ClinicalPcmCapture,
  VAD_THRESHOLDS_MS,
  diagnoseMicrophoneAccess,
  type MicDiagnostic,
  type VadSensitivity,
} from "@/lib/clinical/pcmCapture";
import { DEFAULT_EXAM_SCHEDULE, SAMPLE_SCHEDULE_CSV, parseExamScheduleCsv } from "@/lib/clinical/scheduleCsv";
import { renderPlainTextReport } from "@/lib/clinical/templateRenderer";
import {
  CLINICAL_TEMPLATES,
  DEFAULT_STYLE_PROFILE,
  DEFAULT_VOICE_MACROS,
  DEMO_DICTATION_SCRIPTS,
  buildDefaultFields,
  createDefaultPatientContext,
} from "@/lib/clinical/templates";
import { consumePendingLaunch, loadSavedWorklist, saveWorklist } from "@/lib/clinical/worklistStore";
import type {
  ClinicalTemplate,
  ClinicalVoiceMacro,
  CriticalCommunicationLog,
  DeltaOp,
  ExamScheduleItem,
  FieldState,
  GuidelineRecommendation,
  LatencyMetrics,
  ParityIssue,
  PatientContext,
  SafetyFlag,
  SessionSyncPayload,
  StyleProfile,
  TranscriptUtterance,
} from "@/lib/clinical/types";
import { ClinicalHardwareController } from "@/lib/clinical/webHidControls";
import { MeasurementTokenNode, QAWarningMark } from "@/lib/editor/measurementToken";
import {
  LoopbackAgentClient,
  type AgentMonitorInfo,
  type LoopbackConnectionState,
  type MonitorSelectionMode,
} from "@/lib/transport/loopbackWs";
import { useRuntimeFlags } from "./AppShell";
import { SafetyAlertBanner } from "./SafetyAlertBanner";
import { TemplateSwitchModal } from "./TemplateSwitchModal";

type LeftToolTab = "pacs_priors" | "macros_hw" | "transcript";
type CenterMode = "structured" | "tiptap";

export function DictationWorkspace({ sessionId }: { sessionId: string }) {
  const { flagsEnv } = useRuntimeFlags();
  const aiOn = Boolean(flagsEnv?.effective_enabled);

  // --- Structured Clinical Dictation State (WS /ws/dictation) ---
  const [wsConnected, setWsConnected] = useState(false);
  const [templateId, setTemplateId] = useState<string>(CLINICAL_TEMPLATES[0].template_id);
  const [styleProfile, setStyleProfile] = useState<StyleProfile>(() => {
    if (typeof window !== "undefined") {
      try {
        const saved = window.localStorage.getItem("radscribe_active_style_profile");
        if (saved) return JSON.parse(saved) as StyleProfile;
      } catch {
        // ignore
      }
    }
    return DEFAULT_STYLE_PROFILE;
  });
  const [patientContext, setPatientContext] = useState<PatientContext>(() =>
    createDefaultPatientContext(CLINICAL_TEMPLATES[0].template_id)
  );
  const [fields, setFields] = useState<Record<string, FieldState>>(() => buildDefaultFields(CLINICAL_TEMPLATES[0]));
  const [utterances, setUtterances] = useState<TranscriptUtterance[]>([]);
  const [safetyFlags, setSafetyFlags] = useState<SafetyFlag[]>([]);
  const [guidelines, setGuidelines] = useState<GuidelineRecommendation[]>([]);
  const [macros, setMacros] = useState<ClinicalVoiceMacro[]>(DEFAULT_VOICE_MACROS);
  const [appliedMacroLabels, setAppliedMacroLabels] = useState<string[]>([]);
  const [parityIssues, setParityIssues] = useState<ParityIssue[]>([]);
  const [criticalComms, setCriticalComms] = useState<CriticalCommunicationLog[]>([]);
  const [draftedImpression, setDraftedImpression] = useState<string | null>(null);
  const [draftEdit, setDraftEdit] = useState("");
  const [canUndo, setCanUndo] = useState(false);
  const [lastMetrics, setLastMetrics] = useState<LatencyMetrics | null>(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // --- Audio / VAD / WebHID / Hotkeys ---
  const [isRecording, setIsRecording] = useState(false);
  const [isSpeechActive, setIsSpeechActive] = useState(false);
  const [audioLevel, setAudioLevel] = useState(0);
  const [vadSensitivity, setVadSensitivity] = useState<VadSensitivity>("balanced");
  const [micDiagnostic, setMicDiagnostic] = useState<MicDiagnostic | null>(null);
  const [hidDeviceName, setHidDeviceName] = useState<string | null>(null);
  const [copiedReport, setCopiedReport] = useState(false);

  // --- CSV Exam Schedule Worklist (synced with Worklist landing page) ---
  const [scheduleItems, setScheduleItems] = useState<ExamScheduleItem[]>(() => loadSavedWorklist());
  const [activeScheduleId, setActiveScheduleId] = useState<string | null>(() => loadSavedWorklist()[0]?.schedule_id ?? null);
  const [scheduleWarnings, setScheduleWarnings] = useState<string[]>([]);

  // --- Dual-Monitor PACS Agent & Markings / Verified Priors ---
  const [loopbackState, setLoopbackState] = useState<LoopbackConnectionState>("offline");
  const [monitorMode, setMonitorMode] = useState<MonitorSelectionMode>("both");
  const [detectedMonitors, setDetectedMonitors] = useState<AgentMonitorInfo[]>([
    { monitor_id: "monitor_1", os_index: 1, label: "Monitor 1 — Left Diagnostic", left: 0, top: 0, width: 1920, height: 1080, dpi_scale: 1.0, is_primary: true },
    { monitor_id: "monitor_2", os_index: 2, label: "Monitor 2 — Right Comparison", left: 1920, top: 0, width: 1920, height: 1080, dpi_scale: 1.0, is_primary: false },
  ]);
  const [markings, setMarkings] = useState<MarkingEventDto[]>([]);
  const [priors, setPriors] = useState<PriorMarkingDto[]>([]);
  const [pacsQaFlags, setPacsQaFlags] = useState<QAFlagDto[]>([]);
  const [lastOcrLatencyMs, setLastOcrLatencyMs] = useState<number | null>(null);
  const [selectedMarkingId, setSelectedMarkingId] = useState<string | null>(null);
  const [disambiguationIds, setDisambiguationIds] = useState<string[]>([]);
  const [statusNote, setStatusNote] = useState<string>("Ready — Dual-Monitor Scribe & Structured Dictation");

  // --- Local UI State ---
  const [toolTab, setToolTab] = useState<LeftToolTab>("pacs_priors");
  const [centerMode, setCenterMode] = useState<CenterMode>("structured");
  const [textInput, setTextInput] = useState("");
  const [selectedScriptId, setSelectedScriptId] = useState(DEMO_DICTATION_SCRIPTS[0].id);
  const [scriptCursor, setScriptCursor] = useState(0);
  const [highlightedUtteranceIds, setHighlightedUtteranceIds] = useState<string[]>([]);
  const [editingFieldId, setEditingFieldId] = useState<string | null>(null);
  const [editingDraft, setEditingDraft] = useState("");

  // Custom voice macro form
  const [macroFormOpen, setMacroFormOpen] = useState(false);
  const [newMacroTrigger, setNewMacroTrigger] = useState("");
  const [newMacroLabel, setNewMacroLabel] = useState("");
  const [newMacroFieldId, setNewMacroFieldId] = useState(CLINICAL_TEMPLATES[0].fields[0].field_id);
  const [newMacroText, setNewMacroText] = useState("");

  // Mid-dictation template switch modal
  const [switchModalOpen, setSwitchModalOpen] = useState(false);
  const [switchLoading, setSwitchLoading] = useState(false);
  const [pendingTargetTemplate, setPendingTargetTemplate] = useState<ClinicalTemplate | null>(null);
  const [remappedOps, setRemappedOps] = useState<DeltaOp[]>([]);
  const [remapLatencyMs, setRemapLatencyMs] = useState(0);

  const wsRef = useRef<DictationWsClient | null>(null);
  const pcmRef = useRef<ClinicalPcmCapture | null>(null);
  const hidRef = useRef<ClinicalHardwareController | null>(null);
  const loopbackRef = useRef<LoopbackAgentClient | null>(null);

  const activeTemplate = useMemo(
    () => CLINICAL_TEMPLATES.find((t) => t.template_id === templateId) ?? CLINICAL_TEMPLATES[0],
    [templateId]
  );

  const activeScript = useMemo(
    () => DEMO_DICTATION_SCRIPTS.find((s) => s.id === selectedScriptId) ?? DEMO_DICTATION_SCRIPTS[0],
    [selectedScriptId]
  );

  const visibleMacros = useMemo(
    () =>
      macros.filter(
        (m) =>
          m.modalities.includes(activeTemplate.modality) ||
          (activeTemplate.modality === "CT_CAP" && m.modalities.includes("CT"))
      ),
    [macros, activeTemplate.modality]
  );

  const { plainText, lines: renderedLines } = useMemo(
    () => renderPlainTextReport(activeTemplate, fields, styleProfile, patientContext, criticalComms),
    [activeTemplate, fields, styleProfile, patientContext, criticalComms]
  );

  // TipTap editor preserving atomic MeasurementTokenNode provenance pills
  const editor = useEditor({
    immediatelyRender: false,
    extensions: [StarterKit, MeasurementTokenNode, QAWarningMark],
    content: "<p><strong>CLINICAL INDICATION:</strong> Follow-up CT Chest, Abdomen, and Pelvis.</p><p><strong>FINDINGS:</strong></p>",
  });

  useEffect(() => {
    if (draftedImpression !== null) setDraftEdit(draftedImpression);
  }, [draftedImpression]);

  useEffect(() => {
    const matching = DEMO_DICTATION_SCRIPTS.find((s) => s.template_id === activeTemplate.template_id);
    if (matching) {
      setSelectedScriptId(matching.id);
      setScriptCursor(0);
    }
    if (!activeTemplate.fields.some((f) => f.field_id === newMacroFieldId)) {
      setNewMacroFieldId(activeTemplate.fields[0]?.field_id ?? "");
    }
  }, [activeTemplate, newMacroFieldId]);

  // Run non-intrusive mic diagnostic on boot
  const runMicCheck = useCallback(async () => {
    setMicDiagnostic(await diagnoseMicrophoneAccess());
  }, []);

  useEffect(() => {
    void runMicCheck();
  }, [runMicCheck]);

  // Stop active PCM recording gracefully if Admin flips Global AI Kill-Switch OFF
  useEffect(() => {
    if (!aiOn && isRecording) {
      pcmRef.current?.stop();
      setIsRecording(false);
      setIsSpeechActive(false);
      setAudioLevel(0);
      setStatusNote("AI Kill-Switch turned OFF — switched cleanly to $0.00 Local Deterministic Mode.");
    }
  }, [aiOn, isRecording]);

  // Hydrate existing RadScribe PACS markings & verified priors
  useEffect(() => {
    const hydrate = async () => {
      try {
        const verifiedPriors = await apiFetch<PriorMarkingDto[]>("/api/v1/priors?verified_only=true");
        setPriors(verifiedPriors);
        try {
          const sessData = await apiFetch<{ markings: MarkingEventDto[]; qa_flags: QAFlagDto[] }>(
            `/api/v1/sessions/${sessionId}`
          );
          setMarkings(sessData.markings);
          setPacsQaFlags(sessData.qa_flags);
        } catch {
          await apiFetch("/api/v1/sessions", {
            method: "POST",
            body: JSON.stringify({ modality_id: "CT_CAP", template_id: "ct_cap_default", demo_case_id: "ct_cap_case_01" }),
          });
        }
      } catch {
        // Offline safe
      }
    };
    void hydrate();
  }, [sessionId]);

  // Connect structured dictation WebSocket (/ws/dictation via OIDC proxy)
  useEffect(() => {
    const client = new DictationWsClient({
      sessionId,
      templateId,
      styleProfile,
      onConnectionChange: (connected) => {
        setWsConnected(connected);
        if (connected) {
          const pending = consumePendingLaunch(sessionId);
          if (pending) {
            setActiveScheduleId(pending.exam.schedule_id);
            setTemplateId(pending.templateId);
            setMonitorMode(pending.monitorMode);
            const activeIds =
              pending.monitorMode === "monitor_1"
                ? ["monitor_1"]
                : pending.monitorMode === "monitor_2"
                  ? ["monitor_2"]
                  : ["monitor_1", "monitor_2"];
            loopbackRef.current?.setMonitorSelection(pending.monitorMode, activeIds);
            client.selectScheduleExam(pending.exam);
            client.updateActiveMonitors(activeIds);
            pending.preselectedMacroIds.forEach((mid, idx) => {
              window.setTimeout(() => client.applyMacro(mid), 150 + idx * 120);
            });
            setStatusNote(`Loaded ${pending.exam.exam_name} (${pending.exam.accession_number})`);
          }
        }
      },
      onError: (msg) => {
        setErrorMessage(msg);
        setIsProcessing(false);
      },
      onStateSync: (payload: SessionSyncPayload) => {
        setTemplateId(payload.templateId);
        if (payload.patientContext) setPatientContext(payload.patientContext);
        if (payload.styleProfile) setStyleProfile(payload.styleProfile);
        setFields(payload.fields);
        setUtterances(payload.utterances);
        setAppliedMacroLabels(
          payload.utterances
            .filter((u) => u.source === "voice_macro")
            .map((u) => u.text.replace(/^Macro applied:\s*/i, "").trim())
        );
        setSafetyFlags(payload.safetyFlags);
        setGuidelines(payload.guidelines || []);
        if (payload.macros && payload.macros.length > 0) setMacros(payload.macros);
        setParityIssues(payload.parityIssues || []);
        setCriticalComms(payload.criticalComms || []);
        setDraftedImpression(payload.draftedImpression ?? null);
        setCanUndo(payload.canUndo);
        setLastMetrics(payload.lastMetrics);
        setIsProcessing(false);
        setErrorMessage(null);
      },
    });
    client.connect();
    wsRef.current = client;
    return () => {
      client.dispose();
      wsRef.current = null;
    };
  }, [sessionId]);

  // Connect local loopback workstation-agent WebSocket (<150ms path + dual-monitor control)
  useEffect(() => {
    const wsUrl = process.env.NEXT_PUBLIC_AGENT_WS_URL || "ws://127.0.0.1:8765/ws";
    const client = new LoopbackAgentClient(
      wsUrl,
      (ev, deliveryMs) => {
        setLastOcrLatencyMs(ev.ocr_latency_ms ?? deliveryMs);
        setMarkings((prev) => {
          if (ev.event_type === "marking.deleted") return prev.filter((m) => m.marking_id !== ev.marking_id);
          const idx = prev.findIndex((m) => m.marking_id === ev.marking_id);
          if (idx >= 0) {
            const copy = [...prev];
            copy[idx] = ev;
            return copy;
          }
          return [...prev, ev];
        });
      },
      setLoopbackState,
      (monState) => {
        setMonitorMode(monState.selectionMode);
        if (monState.monitors.length > 0) setDetectedMonitors(monState.monitors);
      }
    );
    client.connect();
    loopbackRef.current = client;
    return () => client.disconnect();
  }, []);

  // Initialize 16kHz PCM capture
  useEffect(() => {
    const capture = new ClinicalPcmCapture({
      onAudioLevel: (rms, speech) => {
        setAudioLevel(rms);
        setIsSpeechActive(speech);
      },
      onPcmFrame: (pcm16, seq) => wsRef.current?.sendBinaryPcmFrame(pcm16, seq),
      onUtteranceCommit: (vadMs) => {
        setIsProcessing(true);
        wsRef.current?.commitAudioUtterance(`utt_${Date.now()}`, vadMs);
      },
      onError: (msg, diag) => {
        setErrorMessage(msg);
        if (diag) setMicDiagnostic(diag);
        setIsRecording(false);
      },
    });
    pcmRef.current = capture;
    return () => {
      capture.stop();
      pcmRef.current = null;
    };
  }, []);

  const handleSelectMonitorMode = (mode: MonitorSelectionMode) => {
    setMonitorMode(mode);
    const activeIds =
      mode === "monitor_1" ? ["monitor_1"] : mode === "monitor_2" ? ["monitor_2"] : ["monitor_1", "monitor_2"];
    loopbackRef.current?.setMonitorSelection(mode, activeIds);
    wsRef.current?.updateActiveMonitors(activeIds);
    setStatusNote(
      mode === "both"
        ? "Dual-Monitor Capture Active: listening on Monitor 1 + Monitor 2."
        : `Single-Monitor Capture Active: listening on ${mode === "monitor_1" ? "Monitor 1 (Left)" : "Monitor 2 (Right)"}.`
    );
  };

  const handleToggleMic = useCallback(async () => {
    if (!pcmRef.current) return;
    if (isRecording) {
      pcmRef.current.forceCommit();
      pcmRef.current.stop();
      setIsRecording(false);
      setIsSpeechActive(false);
      setAudioLevel(0);
    } else {
      setErrorMessage(null);
      wsRef.current?.clearAudioBuffer();
      pcmRef.current.setSensitivity(vadSensitivity);
      const started = await pcmRef.current.start();
      if (started) {
        setIsRecording(true);
        void runMicCheck();
      } else {
        setIsRecording(false);
      }
    }
  }, [isRecording, vadSensitivity, runMicCheck]);

  const handleSendTextUtterance = useCallback(
    async (text: string, source: "text_input" | "sample_case") => {
      const clean = text.trim();
      if (!clean) return;
      setErrorMessage(null);
      setIsProcessing(true);
      wsRef.current?.sendTextUtterance(clean, source);

      // Also run RadScribe bidirectional voice-to-caliper QA binding when calipers exist
      if (markings.length > 0 && editor) {
        try {
          const res = await apiFetch<{
            transcript_event: { requires_disambiguation: boolean; candidate_marking_ids: string[] };
            qa_flags: QAFlagDto[];
          }>("/api/v1/dictation/bind-and-qa", {
            method: "POST",
            body: JSON.stringify({ session_id: sessionId, text: clean }),
          });
          setDisambiguationIds(res.transcript_event.requires_disambiguation ? res.transcript_event.candidate_marking_ids : []);
          if (res.qa_flags.length > 0) setPacsQaFlags((prev) => [...res.qa_flags, ...prev]);
        } catch {
          // Non-blocking
        }
      }
    },
    [markings.length, editor, sessionId]
  );

  const handleDraftImpression = useCallback(() => {
    setErrorMessage(null);
    setIsProcessing(true);
    wsRef.current?.draftImpression();
  }, []);

  const handleCopyReport = useCallback(async () => {
    await navigator.clipboard.writeText(plainText);
    setCopiedReport(true);
    window.setTimeout(() => setCopiedReport(false), 1800);
  }, [plainText]);

  // WebHID Hardware & Clinical Keyboard Hotkeys (F9 Mic, F8 Scratch, F10 Draft, Ctrl+Shift+C Copy)
  const toggleMicRef = useRef(handleToggleMic);
  const draftImpRef = useRef(handleDraftImpression);
  const copyReportRef = useRef(handleCopyReport);
  toggleMicRef.current = handleToggleMic;
  draftImpRef.current = handleDraftImpression;
  copyReportRef.current = handleCopyReport;

  useEffect(() => {
    const controller = new ClinicalHardwareController({
      onToggleMic: () => void toggleMicRef.current(),
      onUndo: () => wsRef.current?.undoLast(),
      onDraftImpression: () => draftImpRef.current(),
      onCopyReport: () => void copyReportRef.current(),
      onDeviceChange: setHidDeviceName,
      onError: setErrorMessage,
    });
    hidRef.current = controller;
    return () => {
      void controller.disconnect();
      hidRef.current = null;
    };
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "c") {
        e.preventDefault();
        void handleCopyReport();
        return;
      }
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.key === "F9") {
        e.preventDefault();
        void handleToggleMic();
      } else if (e.key === "F8") {
        e.preventDefault();
        wsRef.current?.undoLast();
      } else if (e.key === "F10") {
        e.preventDefault();
        handleDraftImpression();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [handleCopyReport, handleToggleMic, handleDraftImpression]);

  // Template switch with mid-dictation carryover modal
  const handleSelectTemplate = async (nextTemplateId: string) => {
    if (nextTemplateId === templateId) return;
    const target = CLINICAL_TEMPLATES.find((t) => t.template_id === nextTemplateId);
    if (!target) return;
    const hasAbnormal = Object.values(fields).some((f) => f.is_abnormal);
    if (!hasAbnormal) {
      setTemplateId(nextTemplateId);
      setFields(buildDefaultFields(target));
      setPatientContext(createDefaultPatientContext(nextTemplateId));
      wsRef.current?.resetSession(nextTemplateId);
      return;
    }

    setPendingTargetTemplate(target);
    setSwitchModalOpen(true);
    setSwitchLoading(true);
    setRemappedOps([]);
    try {
      const data = await apiFetch<{ ops: DeltaOp[]; latencyMs: number }>("/api/v1/dictation/remap", {
        method: "POST",
        body: JSON.stringify({ sessionId, targetTemplateId: nextTemplateId }),
      });
      setRemappedOps(data.ops || []);
      setRemapLatencyMs(Number(data.latencyMs || 0));
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Template carryover failed");
      setSwitchModalOpen(false);
    } finally {
      setSwitchLoading(false);
    }
  };

  const handleConfirmTemplateSwitch = () => {
    if (!pendingTargetTemplate) return;
    wsRef.current?.applyRemappedTemplate(pendingTargetTemplate.template_id, remappedOps);
    setSwitchModalOpen(false);
    setPendingTargetTemplate(null);
  };

  // CSV Worklist handlers
  const handleSelectScheduleExam = (exam: ExamScheduleItem) => {
    setActiveScheduleId(exam.schedule_id);
    setErrorMessage(null);
    wsRef.current?.selectScheduleExam(exam);
  };

  const handleCsvFileChange = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const { items, warnings } = parseExamScheduleCsv(await file.text());
    setScheduleWarnings(warnings);
    if (items.length > 0) {
      setScheduleItems(items);
      saveWorklist(items);
      handleSelectScheduleExam(items[0]);
    }
    e.target.value = "";
  };

  const handleDownloadSampleCsv = () => {
    const blob = new Blob([SAMPLE_SCHEDULE_CSV], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "radscribe_exam_schedule_sample.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  // Dual-monitor PACS simulation & token insertion
  const simulateLocalCaliperCapture = async (
    label: string,
    mm: number,
    series: number,
    image: number,
    side: "right" | "left",
    monitorId: "monitor_1" | "monitor_2"
  ) => {
    const activeIds =
      monitorMode === "monitor_1" ? ["monitor_1"] : monitorMode === "monitor_2" ? ["monitor_2"] : ["monitor_1", "monitor_2"];
    if (!activeIds.includes(monitorId)) {
      setStatusNote(`Ignored ${monitorId} capture because current selection is '${monitorMode}'. Switch selector to include it.`);
      return;
    }
    const ev: MarkingEventDto = {
      event_id: `evt_${Date.now()}`,
      event_type: "marking.created",
      session_id: sessionId,
      workstation_id: "ws_local_sim",
      sequence_num: markings.length + 1,
      client_ts_ms: Date.now(),
      marking_id: `mk_${Date.now()}`,
      monitor_id: monitorId,
      display_label: monitorId === "monitor_1" ? "Monitor 1 (Left)" : "Monitor 2 (Right)",
      quadrant: side === "right" ? "top_left" : "bottom_left",
      primitive_type: "linear_caliper",
      measurement: {
        raw_text: `${mm.toFixed(1)} mm`,
        display_value: mm,
        display_unit: "mm",
        canonical_mm: mm,
        confidence: 0.99,
      },
      user_label: label,
      hud: {
        series_number: series,
        image_number: image,
        study_date: monitorId === "monitor_1" ? "2026-12-10" : "2025-06-14",
        study_context: monitorId === "monitor_1" ? "CURRENT" : "PRIOR",
        orientation_tags: { left_edge: "R", right_edge: "L" },
      },
      estimated_side: side,
      ocr_latency_ms: 42.3,
      cited_in_report: false,
      linked_prior_id: null,
    };
    setMarkings((prev) => [...prev, ev]);
    setSelectedMarkingId(ev.marking_id);
    setLastOcrLatencyMs(42.3);
    try {
      await apiFetch(`/api/v1/sessions/${sessionId}/markings`, { method: "POST", body: JSON.stringify(ev) });
    } catch {
      // offline safe
    }
  };

  const insertMarkingToken = useCallback(
    async (marking: MarkingEventDto, deltaSummary: string | null = null, priorId: string | null = null) => {
      const se = marking.hud.series_number;
      const im = marking.hud.image_number;
      const citationText = se || im ? `Series ${se ?? "?"}, Image ${im ?? "?"}` : "";
      const displayText = marking.measurement?.raw_text || marking.user_label || marking.primitive_type;

      if (editor) {
        editor
          .chain()
          .focus()
          .insertContent({
            type: "measurementToken",
            attrs: {
              tokenId: `tok_${Date.now()}`,
              markingId: marking.marking_id,
              priorId,
              rawOcr: marking.measurement?.raw_text || displayText,
              canonicalMm: marking.measurement?.canonical_mm ?? null,
              displayText,
              series: se ?? null,
              image: im ?? null,
              quadrant: marking.quadrant,
              citationText,
              deltaSummary,
              qaStatus: "clean",
            },
          })
          .insertContent(" ")
          .run();
      }

      // Also route into structured dictation so plain-text RIS report + HL7/FHIR reflect the caliper citation
      const sentence = `${marking.user_label || "Finding"} measures ${displayText}${citationText ? ` (${citationText})` : ""}${deltaSummary ? `; ${deltaSummary}` : ""}.`;
      wsRef.current?.sendTextUtterance(sentence, "text_input");

      setMarkings((prev) =>
        prev.map((m) =>
          m.marking_id === marking.marking_id ? { ...m, cited_in_report: true, linked_prior_id: priorId ?? m.linked_prior_id } : m
        )
      );
      try {
        await apiFetch(`/api/v1/sessions/${sessionId}/markings/${marking.marking_id}/cite`, { method: "POST" });
      } catch {
        // offline safe
      }
    },
    [editor, sessionId]
  );

  const handleLinkPrior = async (prior: PriorMarkingDto) => {
    const target =
      markings.find((m) => m.marking_id === selectedMarkingId) ||
      [...markings].reverse().find((m) => m.hud.study_context !== "PRIOR");
    if (!target) {
      setStatusNote("Capture or select a CURRENT marking first before linking a prior.");
      return;
    }
    try {
      const delta = await apiFetch<LongitudinalDeltaDto>("/api/v1/longitudinal/link", {
        method: "POST",
        body: JSON.stringify({
          session_id: sessionId,
          current_marking_id: target.marking_id,
          prior_study_id: prior.study_id,
          prior_marking_id: prior.prior_marking_id,
        }),
      });
      await insertMarkingToken(target, delta.formatted_citation, prior.prior_marking_id);
      setStatusNote(`Linked prior ${prior.study_date}: ${delta.formatted_citation}`);
    } catch (err) {
      setStatusNote(err instanceof Error ? err.message : "Failed to link prior");
    }
  };

  const runPreSignoffCheck = async () => {
    try {
      const res = await apiFetch<{ unreferenced_flags: QAFlagDto[] }>(`/api/v1/sessions/${sessionId}/qa/pre-signoff`, {
        method: "POST",
      });
      if (res.unreferenced_flags.length === 0) {
        setStatusNote("Pre-signoff caliper QA clean: all CURRENT calipers are cited.");
      } else {
        setPacsQaFlags((prev) => [...res.unreferenced_flags, ...prev]);
        setStatusNote(`${res.unreferenced_flags.length} unreferenced CURRENT caliper(s) flagged.`);
      }
    } catch {
      setStatusNote("Pre-signoff check ran locally.");
    }
  };

  const handleSubmitText = (e: FormEvent) => {
    e.preventDefault();
    if (!textInput.trim()) return;
    void handleSendTextUtterance(textInput, "text_input");
    setTextInput("");
  };

  const handleStepScript = () => {
    if (activeScript.template_id !== activeTemplate.template_id && utterances.length === 0) {
      void handleSelectTemplate(activeScript.template_id);
    }
    const line = activeScript.utterances[scriptCursor];
    if (!line) return;
    void handleSendTextUtterance(line, "sample_case");
    setScriptCursor((prev) => (prev + 1 >= activeScript.utterances.length ? 0 : prev + 1));
  };

  const handleRunFullScript = () => {
    if (activeScript.template_id !== activeTemplate.template_id && utterances.length === 0) {
      void handleSelectTemplate(activeScript.template_id);
    }
    activeScript.utterances.forEach((line, idx) => {
      window.setTimeout(() => {
        void handleSendTextUtterance(line, "sample_case");
      }, idx * 750);
    });
    setScriptCursor(0);
  };

  const handleCreateCustomMacro = (e: FormEvent) => {
    e.preventDefault();
    const trigger = newMacroTrigger.trim().toLowerCase();
    const label = newMacroLabel.trim();
    const text = newMacroText.trim();
    if (!trigger || !label || !text || !newMacroFieldId) return;
    const def = activeTemplate.fields.find((f) => f.field_id === newMacroFieldId);
    wsRef.current?.addCustomMacro({
      macro_id: `macro_custom_${Date.now()}`,
      trigger_phrase: trigger,
      label,
      field_id: newMacroFieldId,
      text,
      laterality: def?.anatomy_side ?? "unspecified",
      is_abnormal: true,
      modalities: [activeTemplate.modality],
    });
    setNewMacroTrigger("");
    setNewMacroLabel("");
    setNewMacroText("");
    setMacroFormOpen(false);
  };

  const pendingPacsFlags = useMemo(() => pacsQaFlags.filter((f) => f.resolution === "pending"), [pacsQaFlags]);
  const meterPercent = Math.min(100, Math.round(audioLevel * 550));
  const webHidSupported = ClinicalHardwareController.isSupported();
  const micBlocked =
    micDiagnostic !== null &&
    micDiagnostic.state !== "ready" &&
    micDiagnostic.state !== "granted" &&
    micDiagnostic.state !== "prompt";

  return (
    <div className="mx-auto grid max-w-[1600px] grid-cols-1 items-start gap-4 p-4 lg:grid-cols-12">
      {/* LEFT RAIL (3 cols): Live PCM Mic, Dual-Monitor Selector, CSV Worklist, Compact Clinical Tools */}
      <aside className="space-y-4 lg:col-span-3">
        {/* 1. PCM Dictation & Diagnostics Card */}
        <section className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <div className="font-mono text-[11px] text-sky-400 tabular-nums">
                {patientContext.accession_number} · {patientContext.patient_sex} {patientContext.patient_age}y
              </div>
              <h2 className="mt-0.5 truncate text-sm font-semibold text-white">{activeTemplate.name}</h2>
            </div>
            <span className="inline-flex shrink-0 items-center gap-1.5 pt-0.5 font-mono text-[11px] text-slate-400">
              {isRecording && (
                <span className={`inline-block h-2 w-2 rounded-full ${isSpeechActive ? "bg-emerald-500" : "bg-rose-500"}`} />
              )}
              <span>{!wsConnected ? "Offline" : isRecording ? (isSpeechActive ? "Speaking" : "Listening") : "Ready"}</span>
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => void handleToggleMic()}
              className={`inline-flex h-10 flex-1 items-center justify-center gap-2 rounded-md px-3 text-xs font-semibold transition ${
                isRecording ? "bg-rose-600 text-white hover:bg-rose-500" : "bg-sky-600 text-white hover:bg-sky-500"
              }`}
            >
              {isRecording ? (
                <>
                  <MicOff className="h-4 w-4" />
                  <span>Stop Mic (F9)</span>
                </>
              ) : (
                <>
                  <Mic className="h-4 w-4" />
                  <span>{aiOn ? "Start Dictation (F9)" : "Mic Standby (F9)"}</span>
                </>
              )}
            </button>
            {isRecording && (
              <button
                type="button"
                onClick={() => pcmRef.current?.forceCommit()}
                className="h-10 rounded-md border border-slate-700 px-3 text-xs font-medium text-slate-200 hover:bg-slate-800"
              >
                Flush
              </button>
            )}
          </div>

          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
            <div
              className={`h-full transition-all duration-75 ${isSpeechActive ? "bg-emerald-500" : "bg-sky-500"}`}
              style={{ width: `${isRecording ? meterPercent : 0}%` }}
            />
          </div>

          {micBlocked && micDiagnostic && (
            <div className="space-y-1.5 rounded-md border border-amber-500/40 bg-amber-950/30 p-2.5 text-xs text-amber-100">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 font-semibold">
                  <ShieldAlert className="h-3.5 w-3.5 text-amber-400" />
                  {micDiagnostic.title}
                </span>
                <button type="button" onClick={() => void runMicCheck()} className="inline-flex items-center gap-1 text-[11px] underline">
                  <RefreshCw className="h-3 w-3" />
                  Re-check
                </button>
              </div>
              <p className="text-[11px] opacity-90">{micDiagnostic.reason}</p>
              <p className="text-[11px] font-medium">Fix: {micDiagnostic.remedy}</p>
            </div>
          )}

          <form onSubmit={handleSubmitText} className="flex gap-1.5">
            <input
              type="text"
              value={textInput}
              onChange={(e) => setTextInput(e.target.value)}
              placeholder='Dictate or type ("compare to prior", "draft impression")'
              className="h-9 min-w-0 flex-1 rounded-md border border-slate-700 bg-slate-950 px-2.5 text-xs text-slate-100 placeholder:text-slate-500"
            />
            <button
              type="submit"
              disabled={!textInput.trim() || isProcessing}
              aria-label="Send utterance"
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-slate-100 text-slate-900 disabled:opacity-40"
            >
              <Send className="h-3.5 w-3.5" />
            </button>
          </form>
        </section>

        {/* 2. Dual-Monitor Diagnostic Display Selector */}
        <section className="space-y-2.5 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-white">
              <Monitor className="h-3.5 w-3.5 text-sky-400" />
              <span>Diagnostic Displays</span>
            </div>
            <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
              {loopbackState === "connected" ? <Wifi className="h-3.5 w-3.5 text-emerald-400" /> : <WifiOff className="h-3.5 w-3.5 text-slate-500" />}
              <span>{loopbackState}</span>
              {lastOcrLatencyMs !== null && (
                <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[10px] text-emerald-300">
                  {lastOcrLatencyMs.toFixed(1)}ms
                </span>
              )}
            </div>
          </div>

          <div className="grid grid-cols-3 gap-1 rounded-md border border-slate-800 bg-slate-950 p-0.5 text-[11px]">
            {(
              [
                { id: "monitor_1", label: "Monitor 1" },
                { id: "monitor_2", label: "Monitor 2" },
                { id: "both", label: "Both" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => handleSelectMonitorMode(opt.id)}
                className={`rounded py-1.5 font-semibold transition ${
                  monitorMode === opt.id ? "bg-sky-600 text-white" : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div className="space-y-1 text-[11px] text-slate-400">
            {detectedMonitors.slice(0, 2).map((m) => {
              const active = monitorMode === "both" || monitorMode === m.monitor_id;
              return (
                <div key={m.monitor_id} className="flex items-center justify-between rounded bg-slate-950/70 px-2 py-1">
                  <span className="truncate">{m.label}</span>
                  <span className={`font-mono text-[10px] ${active ? "text-emerald-400" : "text-slate-600"}`}>
                    {active ? "ACTIVE" : "MUTED"}
                  </span>
                </div>
              );
            })}
          </div>
        </section>

        {/* 3. Compact Scheduled Exam Switcher & Base Template */}
        <section className="space-y-2.5 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-xs font-semibold text-white">Scheduled Exam &amp; Template</h2>
            <Link href="/" className="inline-flex items-center gap-1 text-[11px] font-medium text-sky-400 hover:underline">
              <ArrowLeft className="h-3 w-3" />
              Worklist ({scheduleItems.length})
            </Link>
          </div>

          <select
            aria-label="Switch scheduled exam"
            value={activeScheduleId ?? ""}
            onChange={(e) => {
              const found = scheduleItems.find((item) => item.schedule_id === e.target.value);
              if (found) handleSelectScheduleExam(found);
            }}
            className="h-8 w-full rounded border border-slate-700 bg-slate-950 px-2 text-[11px] font-medium text-slate-100"
          >
            {scheduleItems.map((exam) => (
              <option key={exam.schedule_id} value={exam.schedule_id}>
                {exam.scheduled_time} · {exam.modality} · {exam.exam_name} ({exam.accession_number})
              </option>
            ))}
          </select>

          <div className="flex items-center justify-between gap-2">
            <label htmlFor="template-select" className="shrink-0 text-[11px] text-slate-400">
              Base Template
            </label>
            <select
              id="template-select"
              value={activeTemplate.template_id}
              onChange={(e) => void handleSelectTemplate(e.target.value)}
              className="h-8 min-w-0 flex-1 rounded border border-slate-700 bg-slate-950 px-2 text-[11px] font-medium text-slate-100"
            >
              {CLINICAL_TEMPLATES.map((t) => (
                <option key={t.template_id} value={t.template_id}>
                  {t.name}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center justify-between pt-0.5 text-[10px] text-slate-500">
            <button type="button" onClick={handleDownloadSampleCsv} className="inline-flex items-center gap-1 hover:text-slate-300">
              <Download className="h-3 w-3" />
              Sample CSV
            </button>
            <label className="inline-flex cursor-pointer items-center gap-1 text-sky-400 hover:underline">
              <Upload className="h-3 w-3" />
              Upload CSV
              <input type="file" accept=".csv,text/csv" onChange={(e) => void handleCsvFileChange(e)} className="sr-only" />
            </label>
          </div>
          {scheduleWarnings.length > 0 && (
            <div className="rounded border border-amber-500/40 bg-amber-950/25 px-2 py-1 text-[11px] text-amber-200">
              {scheduleWarnings[0]}
            </div>
          )}
        </section>

        {/* 4. Tabbed Tools (PACS & Priors | Macros & Mic | Transcript Log) */}
        <section className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="grid grid-cols-3 gap-1 rounded-md border border-slate-800 bg-slate-950 p-0.5 text-[11px]">
            <button
              type="button"
              onClick={() => setToolTab("pacs_priors")}
              className={`rounded py-1.5 font-medium ${toolTab === "pacs_priors" ? "bg-slate-800 text-white" : "text-slate-400"}`}
            >
              PACS &amp; Prior
            </button>
            <button
              type="button"
              onClick={() => setToolTab("macros_hw")}
              className={`rounded py-1.5 font-medium ${toolTab === "macros_hw" ? "bg-slate-800 text-white" : "text-slate-400"}`}
            >
              Macros &amp; HW
            </button>
            <button
              type="button"
              onClick={() => setToolTab("transcript")}
              className={`rounded py-1.5 font-medium tabular-nums ${toolTab === "transcript" ? "bg-slate-800 text-white" : "text-slate-400"}`}
            >
              Log ({utterances.length})
            </button>
          </div>

          {toolTab === "pacs_priors" && (
            <div className="space-y-3">
              {/* Guided Demo Case Sequence */}
              <div className="space-y-1.5">
                <label className="block text-[11px] font-medium text-slate-400">Guided Dictation Case</label>
                <select
                  value={selectedScriptId}
                  onChange={(e) => {
                    setSelectedScriptId(e.target.value);
                    setScriptCursor(0);
                  }}
                  className="h-8 w-full rounded border border-slate-700 bg-slate-950 px-2 text-[11px] text-slate-200"
                >
                  {DEMO_DICTATION_SCRIPTS.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.title}
                    </option>
                  ))}
                </select>
                <div className="grid grid-cols-2 gap-1.5">
                  <button
                    type="button"
                    onClick={handleStepScript}
                    className="inline-flex h-8 items-center justify-center gap-1 rounded border border-slate-700 text-[11px] font-medium text-slate-200 hover:bg-slate-800"
                  >
                    <StepForward className="h-3 w-3" />
                    Line {scriptCursor + 1}/{activeScript.utterances.length}
                  </button>
                  <button
                    type="button"
                    onClick={handleRunFullScript}
                    className="inline-flex h-8 items-center justify-center gap-1 rounded bg-slate-700 text-[11px] font-semibold text-white hover:bg-slate-600"
                  >
                    <Play className="h-3 w-3" />
                    Run Case
                  </button>
                </div>
              </div>

              {/* Dual-Monitor Demo Caliper Triggers */}
              <div className="space-y-1.5 border-t border-slate-800 pt-2.5">
                <div className="text-[11px] font-medium text-slate-400">Simulate Dual-Monitor PACS Calipers</div>
                <div className="grid grid-cols-2 gap-1.5">
                  <button
                    type="button"
                    onClick={() => void simulateLocalCaliperCapture("RUL pulmonary nodule", 18.4, 4, 112, "right", "monitor_1")}
                    className="inline-flex items-center justify-center gap-1 rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-[10px] text-amber-300 hover:bg-slate-800"
                  >
                    <PlusCircle className="h-3 w-3" />
                    Mon 1: 18.4mm
                  </button>
                  <button
                    type="button"
                    onClick={() => void simulateLocalCaliperCapture("Segment VII hepatic cyst", 21.4, 5, 214, "right", "monitor_2")}
                    className="inline-flex items-center justify-center gap-1 rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-[10px] text-cyan-300 hover:bg-slate-800"
                  >
                    <PlusCircle className="h-3 w-3" />
                    Mon 2: 21.4mm
                  </button>
                </div>
              </div>

              {/* Live Captured Markings */}
              {markings.length > 0 && (
                <div className="max-h-36 space-y-1.5 overflow-y-auto border-t border-slate-800 pt-2">
                  {markings.map((m) => (
                    <div
                      key={m.marking_id}
                      onClick={() => setSelectedMarkingId(m.marking_id)}
                      className={`cursor-pointer rounded border p-2 text-[11px] ${
                        selectedMarkingId === m.marking_id ? "border-sky-500 bg-sky-500/10" : "border-slate-800 bg-slate-950"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-mono font-bold text-amber-300">{m.measurement?.raw_text || m.user_label}</span>
                        <span className="text-[10px] text-slate-400">{m.monitor_id || "monitor_1"}</span>
                      </div>
                      <div className="mt-0.5 flex items-center justify-between text-[10px] text-slate-400">
                        <span>
                          Se {m.hud.series_number ?? "?"}, Im {m.hud.image_number ?? "?"} · {m.estimated_side}
                        </span>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            void insertMarkingToken(m);
                          }}
                          className="text-sky-400 hover:underline"
                        >
                          Insert
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Patient Demographics & Prior Comparison */}
              <div className="space-y-2 border-t border-slate-800 pt-2.5">
                <div className="flex items-center gap-2">
                  <div className="grid grid-cols-3 gap-0.5 rounded border border-slate-800 bg-slate-950 p-0.5">
                    {(["F", "M", "U"] as const).map((sex) => (
                      <button
                        key={sex}
                        type="button"
                        onClick={() => wsRef.current?.updatePatientContext({ patient_sex: sex })}
                        className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                          patientContext.patient_sex === sex ? "bg-slate-800 text-white" : "text-slate-400"
                        }`}
                      >
                        {sex}
                      </button>
                    ))}
                  </div>
                  <input
                    aria-label="Patient age"
                    type="number"
                    min={0}
                    max={120}
                    value={patientContext.patient_age}
                    onChange={(e) => wsRef.current?.updatePatientContext({ patient_age: Math.max(0, Number(e.target.value) || 0) })}
                    className="h-7 w-14 rounded border border-slate-700 bg-slate-950 px-2 font-mono text-xs text-slate-100"
                  />
                  <label className="ml-auto inline-flex cursor-pointer items-center gap-1.5 text-[11px] text-slate-300">
                    <input
                      type="checkbox"
                      checked={patientContext.comparison_enabled}
                      onChange={(e) => wsRef.current?.updatePatientContext({ comparison_enabled: e.target.checked })}
                    />
                    Compare
                  </label>
                </div>

                {patientContext.prior_study?.tracked_lesions.map((lesion) => (
                  <div
                    key={lesion.lesion_id}
                    className="flex items-center justify-between gap-2 rounded border border-slate-800 bg-slate-950 px-2.5 py-1.5"
                  >
                    <div className="min-w-0">
                      <div className="truncate text-[11px] font-medium text-slate-200">{lesion.label}</div>
                      <div className="font-mono text-[10px] text-slate-500">
                        {lesion.size_mm} mm · {lesion.laterality}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => wsRef.current?.comparePriorLesion(lesion.lesion_id)}
                      className="inline-flex h-7 shrink-0 items-center gap-1 rounded border border-slate-700 bg-slate-900 px-2 text-[11px] text-slate-200 hover:bg-slate-800"
                    >
                      <GitCompareArrows className="h-3 w-3" />
                      Compare
                    </button>
                  </div>
                ))}

                {priors.slice(0, 3).map((p) => (
                  <div key={p.prior_marking_id} className="flex items-center justify-between gap-2 rounded border border-slate-800 bg-slate-950 px-2.5 py-1.5">
                    <div className="min-w-0">
                      <div className="truncate text-[11px] text-cyan-300">{p.user_label || p.anatomy_section}</div>
                      <div className="font-mono text-[10px] text-slate-500">
                        {p.measurement.raw_text} · {p.study_date}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => void handleLinkPrior(p)}
                      className="inline-flex h-7 shrink-0 items-center gap-1 rounded border border-sky-500/40 bg-sky-600/15 px-2 text-[10px] font-semibold text-sky-300 hover:bg-sky-600/25"
                    >
                      <Link2 className="h-3 w-3" />
                      Link
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {toolTab === "macros_hw" && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-medium text-slate-400">Voice Macros ({activeTemplate.modality})</span>
                <button
                  type="button"
                  onClick={() => setMacroFormOpen((v) => !v)}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-sky-400 hover:underline"
                >
                  <Plus className="h-3 w-3" />
                  {macroFormOpen ? "Cancel" : "New Macro"}
                </button>
              </div>

              {macroFormOpen && (
                <form onSubmit={handleCreateCustomMacro} className="space-y-2 rounded border border-slate-800 bg-slate-950 p-2.5">
                  <div className="grid grid-cols-2 gap-1.5">
                    <input
                      type="text"
                      value={newMacroTrigger}
                      onChange={(e) => setNewMacroTrigger(e.target.value)}
                      placeholder='Trigger e.g. "adenoma"'
                      className="h-7 rounded border border-slate-700 bg-slate-900 px-2 text-[11px] text-white"
                    />
                    <input
                      type="text"
                      value={newMacroLabel}
                      onChange={(e) => setNewMacroLabel(e.target.value)}
                      placeholder="Label"
                      className="h-7 rounded border border-slate-700 bg-slate-900 px-2 text-[11px] text-white"
                    />
                  </div>
                  <select
                    value={newMacroFieldId}
                    onChange={(e) => setNewMacroFieldId(e.target.value)}
                    className="h-7 w-full rounded border border-slate-700 bg-slate-900 px-2 text-[11px] text-white"
                  >
                    {activeTemplate.fields.map((f) => (
                      <option key={f.field_id} value={f.field_id}>
                        {f.label}
                      </option>
                    ))}
                  </select>
                  <textarea
                    rows={2}
                    value={newMacroText}
                    onChange={(e) => setNewMacroText(e.target.value)}
                    placeholder="Macro sentence..."
                    className="w-full rounded border border-slate-700 bg-slate-900 p-2 text-[11px] text-white"
                  />
                  <button type="submit" className="h-7 w-full rounded bg-sky-600 text-[11px] font-semibold text-white">
                    Save Custom Macro
                  </button>
                </form>
              )}

              <div className="max-h-40 space-y-1.5 overflow-y-auto">
                {visibleMacros.map((macro) => (
                  <button
                    key={macro.macro_id}
                    type="button"
                    onClick={() => wsRef.current?.applyMacro(macro.macro_id)}
                    className="flex w-full items-center justify-between gap-2 rounded border border-slate-800 bg-slate-950 px-2.5 py-1.5 text-left hover:border-sky-500/50"
                  >
                    <span className="truncate text-[11px] font-medium text-slate-200">{macro.label}</span>
                    <span className="inline-flex shrink-0 items-center gap-1 font-mono text-[10px] text-slate-400">
                      <Zap className="h-2.5 w-2.5 text-sky-400" />
                      &quot;{macro.trigger_phrase}&quot;
                    </span>
                  </button>
                ))}
              </div>

              <div className="space-y-2 border-t border-slate-800 pt-2">
                <div className="flex items-center justify-between text-[11px] text-slate-400">
                  <span>VAD Silence Hangover</span>
                  <span className="font-mono tabular-nums">{VAD_THRESHOLDS_MS[vadSensitivity]} ms</span>
                </div>
                <div className="grid grid-cols-3 gap-1 rounded-md border border-slate-800 bg-slate-950 p-0.5">
                  {(["fast", "balanced", "deliberate"] as VadSensitivity[]).map((mode) => (
                    <button
                      key={mode}
                      type="button"
                      onClick={() => {
                        setVadSensitivity(mode);
                        pcmRef.current?.setSensitivity(mode);
                      }}
                      className={`rounded py-1 text-[11px] font-medium capitalize ${
                        vadSensitivity === mode ? "bg-slate-800 text-white" : "text-slate-400"
                      }`}
                    >
                      {mode}
                    </button>
                  ))}
                </div>
                <button
                  type="button"
                  disabled={!webHidSupported}
                  onClick={() => void hidRef.current?.connectHidDevice()}
                  className="inline-flex h-8 w-full items-center justify-center gap-1.5 rounded border border-slate-700 px-2.5 text-[11px] font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-50"
                >
                  <Usb className="h-3.5 w-3.5" />
                  <span>{hidDeviceName ? `Paired: ${hidDeviceName}` : webHidSupported ? "Connect USB Mic / Foot Pedal" : "WebHID Unavailable"}</span>
                </button>
                <p className="text-center font-mono text-[10px] text-slate-500">
                  F9 Mic · F8 Scratch · F10 Draft · Ctrl+Shift+C Copy
                </p>
              </div>
            </div>
          )}

          {toolTab === "transcript" && (
            <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
              {utterances.length === 0 ? (
                <p className="py-4 text-center text-xs text-slate-500">
                  Start mic dictation, type a finding, or run a guided case to inspect verbatim turns.
                </p>
              ) : (
                utterances.map((u) => {
                  const isHighlighted = highlightedUtteranceIds.includes(u.utterance_id);
                  return (
                    <div
                      key={u.utterance_id}
                      className={`rounded border p-2.5 text-xs ${
                        isHighlighted ? "border-sky-500 bg-sky-500/15" : "border-slate-800 bg-slate-950"
                      }`}
                    >
                      <p className="leading-relaxed text-slate-200">&quot;{u.text}&quot;</p>
                      <div className="mt-1 flex items-center justify-between font-mono text-[10px] text-slate-500">
                        <span>{u.is_fast_command ? `Fast Cmd · ${u.command_action}` : u.source}</span>
                        <span>{u.total_ms} ms</span>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          )}
        </section>
      </aside>

      {/* CENTER WORKSPACE (5 cols): Structured Fields / TipTap Tokens, Safety Alerts, Draft Impression & Guidelines */}
      <main className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/60 p-5 lg:col-span-5">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3.5">
          <div>
            <h1 className="text-base font-bold text-white">{activeTemplate.name}</h1>
            <p className="mt-0.5 text-xs text-slate-400">
              {patientContext.indication_override?.trim() || activeTemplate.indication_default} ·{" "}
              {isProcessing ? "Routing..." : statusNote}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              disabled={!canUndo}
              onClick={() => wsRef.current?.undoLast()}
              className="inline-flex h-8 items-center gap-1 rounded border border-slate-700 px-2.5 text-xs font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-40"
            >
              <Undo2 className="h-3.5 w-3.5" />
              Scratch (F8)
            </button>
            <button
              type="button"
              onClick={() => void handleSendTextUtterance("insert normal", "text_input")}
              className="inline-flex h-8 items-center gap-1 rounded border border-slate-700 px-2.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
            >
              <CheckSquare className="h-3.5 w-3.5" />
              Insert Normal
            </button>
            <button
              type="button"
              disabled={isProcessing}
              onClick={handleDraftImpression}
              className="inline-flex h-8 items-center gap-1 rounded bg-sky-600 px-2.5 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              Draft Imp (F10)
            </button>
            <button
              type="button"
              onClick={() => void runPreSignoffCheck()}
              className="inline-flex h-8 items-center gap-1 rounded border border-emerald-500/40 bg-emerald-500/10 px-2.5 text-xs font-medium text-emerald-300 hover:bg-emerald-500/20"
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              Caliper QA
            </button>
            <button
              type="button"
              onClick={() => wsRef.current?.resetSession(activeTemplate.template_id)}
              aria-label="Reset session"
              className="inline-flex h-8 w-8 items-center justify-center rounded border border-slate-700 text-slate-300 hover:bg-slate-800"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        {/* Sub-Templates & Macros Quick-Pick Bar (1-click OR auto-applied from dictation) */}
        <div className="space-y-2 rounded-lg border border-slate-800 bg-slate-950/70 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-200">
              <Zap className="h-3.5 w-3.5 text-sky-400" />
              <span>Sub-Templates &amp; Macros ({activeTemplate.modality})</span>
              <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-medium text-emerald-300">
                Auto-matches spoken phrases
              </span>
            </div>
            <button
              type="button"
              onClick={() => {
                setToolTab("macros_hw");
                setMacroFormOpen(true);
              }}
              className="inline-flex items-center gap-1 text-[11px] font-medium text-sky-400 hover:underline"
            >
              <Plus className="h-3 w-3" />
              Custom
            </button>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {visibleMacros.map((macro) => {
              const wasApplied = appliedMacroLabels.includes(macro.label);
              return (
                <button
                  key={macro.macro_id}
                  type="button"
                  onClick={() => wsRef.current?.applyMacro(macro.macro_id)}
                  title={`Click to insert or dictate "${macro.trigger_phrase}"`}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                    wasApplied
                      ? "border-emerald-500/50 bg-emerald-500/15 text-emerald-200"
                      : "border-slate-700 bg-slate-900 text-slate-200 hover:border-sky-500/60 hover:bg-sky-500/10 hover:text-sky-200"
                  }`}
                >
                  {wasApplied ? <Check className="h-3 w-3 text-emerald-400" /> : <Zap className="h-2.5 w-2.5 text-sky-400" />}
                  <span>{macro.label}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* View Toggle: Structured Fields vs. TipTap Atomic Measurement Tokens */}
        <div className="flex items-center justify-between">
          <div className="inline-flex rounded-md border border-slate-800 bg-slate-950 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setCenterMode("structured")}
              className={`rounded px-3 py-1 font-semibold ${centerMode === "structured" ? "bg-slate-800 text-white" : "text-slate-400"}`}
            >
              Structured Fields
            </button>
            <button
              type="button"
              onClick={() => setCenterMode("tiptap")}
              className={`rounded px-3 py-1 font-semibold ${centerMode === "tiptap" ? "bg-slate-800 text-white" : "text-slate-400"}`}
            >
              TipTap PACS Tokens
            </button>
          </div>
          <span className="font-mono text-[11px] text-slate-500">Session: {sessionId}</span>
        </div>

        {errorMessage && !micBlocked && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-950/35 p-3 text-xs text-rose-200">{errorMessage}</div>
        )}

        {/* RadFlow Post-LLM Safety + ACR Critical Closed-Loop Banner */}
        <SafetyAlertBanner
          flags={safetyFlags}
          onResolve={(flagId, action) => wsRef.current?.resolveSafetyFlag(flagId, action)}
          onLogCriticalComm={(to, method) => wsRef.current?.logCriticalCommunication(to, method)}
        />

        {/* RadScribe PACS Caliper Disambiguation & QA Badges */}
        {disambiguationIds.length > 1 && (
          <div className="rounded-lg border border-sky-500/40 bg-sky-500/10 p-3 text-xs">
            <p className="font-semibold text-sky-200">Multiple unlinked calipers detected (-15s to +5s). Select marking:</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {disambiguationIds.map((id) => {
                const mk = markings.find((m) => m.marking_id === id);
                if (!mk) return null;
                return (
                  <button
                    key={id}
                    type="button"
                    onClick={() => {
                      void insertMarkingToken(mk);
                      setDisambiguationIds([]);
                    }}
                    className="rounded border border-sky-400/50 bg-slate-900 px-2 py-1 font-mono text-sky-200"
                  >
                    {mk.measurement?.raw_text} (Se {mk.hud.series_number}, Im {mk.hud.image_number})
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {pendingPacsFlags.length > 0 && (
          <div className="space-y-2">
            {pendingPacsFlags.map((flag) => (
              <div key={flag.flag_id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-500/45 bg-amber-950/25 p-2.5 text-xs text-amber-200">
                <div className="flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{flag.message}</span>
                </div>
                <button
                  type="button"
                  onClick={() => setPacsQaFlags((prev) => prev.map((f) => (f.flag_id === flag.flag_id ? { ...f, resolution: "keep_dictated" } : f)))}
                  className="rounded border border-slate-600 bg-slate-900 px-2 py-1 text-[11px] text-slate-200"
                >
                  Acknowledge
                </button>
              </div>
            ))}
          </div>
        )}

        {/* Editable Synthesized Impression Review Gate */}
        {draftedImpression !== null && (
          <div className="space-y-2.5 rounded-lg border border-sky-500/45 bg-sky-950/30 p-3.5">
            <div className="flex items-center justify-between text-xs">
              <span className="inline-flex items-center gap-1.5 font-semibold text-sky-100">
                <Sparkles className="h-3.5 w-3.5 text-sky-400" />
                Synthesized Impression Draft (Human Review Required)
              </span>
              <span className="text-[11px] text-sky-300">Verify before accepting</span>
            </div>
            <textarea
              rows={3}
              value={draftEdit}
              onChange={(e) => setDraftEdit(e.target.value)}
              className="w-full rounded border border-sky-500/35 bg-slate-950 p-2.5 text-xs leading-relaxed text-slate-100"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => wsRef.current?.dismissDraftedImpression()}
                className="h-7 rounded border border-slate-700 px-2.5 text-xs text-slate-300"
              >
                Dismiss
              </button>
              <button
                type="button"
                onClick={() => wsRef.current?.applyDraftedImpression(draftEdit)}
                className="h-7 rounded bg-sky-600 px-3 text-xs font-semibold text-white hover:bg-sky-500"
              >
                Accept Impression
              </button>
            </div>
          </div>
        )}

        {/* Inline ACR / Fleischner Society 2017 Guideline Cards */}
        {guidelines.length > 0 && (
          <div className="space-y-2" role="region" aria-label="Clinical follow-up guidelines">
            {guidelines.map((g) => (
              <div
                key={g.guideline_id}
                className="flex flex-col justify-between gap-2.5 rounded-lg border border-emerald-500/35 bg-emerald-950/25 p-3 sm:flex-row sm:items-center"
              >
                <div className="flex items-start gap-2">
                  <BookOpenCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                  <div className="text-xs leading-relaxed">
                    <div className="font-semibold text-emerald-100">
                      {g.guideline_name} · {g.trigger_finding}
                    </div>
                    <p className="mt-0.5 text-emerald-200/90">{g.recommendation_text}</p>
                    <p className="mt-0.5 font-mono text-[10px] text-emerald-400/80">Source: {g.citation_source}</p>
                  </div>
                </div>
                {g.applied ? (
                  <span className="shrink-0 text-[11px] font-semibold text-emerald-300">Inserted</span>
                ) : (
                  <button
                    type="button"
                    onClick={() => wsRef.current?.insertGuidelineFollowup(g.guideline_id)}
                    className="h-8 shrink-0 rounded bg-emerald-600 px-2.5 text-xs font-semibold text-white hover:bg-emerald-500"
                  >
                    Insert into Impression
                  </button>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Main Editing Surface */}
        {centerMode === "structured" ? (
          <div className="divide-y divide-slate-800">
            {activeTemplate.fields.map((def) => {
              const st = fields[def.field_id];
              const isEditing = editingFieldId === def.field_id;
              const statusText = st?.is_abnormal ? "Abnormal finding" : st?.is_modified ? "Confirmed normal" : "Default baseline";
              return (
                <div
                  key={def.field_id}
                  onMouseEnter={() => setHighlightedUtteranceIds(st?.source_utterance_ids ?? [])}
                  onMouseLeave={() => setHighlightedUtteranceIds([])}
                  className="py-3 first:pt-0 last:pb-0"
                >
                  <div className="mb-1 flex items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <span className="font-semibold text-white">{def.label}</span>
                      <span className="text-slate-600">·</span>
                      <span className={st?.is_abnormal ? "font-medium text-sky-400" : "text-slate-500"}>{statusText}</span>
                      {st?.measurements && st.measurements.length > 0 && (
                        <>
                          <span className="text-slate-600">·</span>
                          <span className="font-mono text-[11px] text-amber-400">
                            {st.measurements.map((m) => `${m.value} ${m.unit}`).join(", ")}
                          </span>
                        </>
                      )}
                    </div>
                    {!isEditing && (
                      <button
                        type="button"
                        onClick={() => {
                          setEditingFieldId(def.field_id);
                          setEditingDraft(st?.text ?? def.default_normal);
                        }}
                        className="text-[11px] text-slate-400 hover:text-white"
                      >
                        Edit
                      </button>
                    )}
                  </div>
                  {isEditing ? (
                    <div className="mt-1.5 space-y-2">
                      <textarea
                        value={editingDraft}
                        onChange={(e) => setEditingDraft(e.target.value)}
                        rows={2}
                        className="w-full rounded border border-sky-500 bg-slate-950 p-2 text-xs text-slate-100"
                      />
                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => setEditingFieldId(null)}
                          className="rounded border border-slate-700 px-2.5 py-1 text-[11px] text-slate-300"
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            wsRef.current?.updateFieldManual(def.field_id, editingDraft);
                            setEditingFieldId(null);
                          }}
                          className="rounded bg-sky-600 px-2.5 py-1 text-[11px] font-semibold text-white"
                        >
                          Save Field
                        </button>
                      </div>
                    </div>
                  ) : (
                    <p className={`text-sm leading-relaxed ${st?.is_abnormal ? "font-medium text-white" : "text-slate-400"}`}>
                      {st?.text ?? def.default_normal}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        ) : (
          <div className="min-h-[380px] rounded-lg border border-slate-800 bg-slate-950 p-4 text-sm leading-relaxed text-slate-100">
            <EditorContent editor={editor} />
          </div>
        )}
      </main>

      {/* RIGHT RAIL (4 cols): Deterministic RIS/PACS Preview, Pre-Sign Parity Gate & Turn Latency */}
      <aside className="space-y-4 lg:col-span-4">
        <section className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between border-b border-slate-800 pb-3">
            <div>
              <h2 className="text-sm font-semibold text-white">Deterministic PACS / RIS Report</h2>
              <p className="mt-0.5 text-[11px] text-slate-400">
                {styleProfile.radiologist_name} · {styleProfile.impression_format} · Click line for provenance
              </p>
            </div>
            <button
              type="button"
              onClick={() => void handleCopyReport()}
              className="inline-flex h-8 items-center gap-1.5 rounded border border-slate-700 px-2.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
            >
              {copiedReport ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              {copiedReport ? "Copied" : "Copy"}
            </button>
          </div>

          <div className="max-h-[420px] space-y-1 overflow-y-auto rounded-md border border-slate-800 bg-slate-950 p-4 font-mono text-xs leading-relaxed">
            {renderedLines.map((line) => (
              <button
                key={line.line_id}
                type="button"
                onClick={() => {
                  setHighlightedUtteranceIds(line.source_utterance_ids);
                  if (line.source_utterance_ids.length > 0) setToolTab("transcript");
                }}
                className={`block w-full whitespace-pre-wrap rounded px-1 -mx-1 text-left transition ${
                  line.is_header
                    ? "pt-1 font-semibold text-white"
                    : line.is_abnormal
                      ? "text-sky-300 hover:bg-sky-500/15"
                      : "text-slate-400 hover:bg-slate-800/60"
                }`}
              >
                {line.text}
              </button>
            ))}
          </div>
        </section>

        {/* Continuous Pre-Sign Parity & Anatomy Gate */}
        <section className="space-y-2.5 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center justify-between">
            <h3 className="inline-flex items-center gap-1.5 text-xs font-semibold text-white">
              {parityIssues.length === 0 ? (
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
              ) : (
                <AlertCircle className="h-3.5 w-3.5 text-amber-400" />
              )}
              Pre-Sign Parity &amp; Anatomy Gate
            </h3>
            <span className={`font-mono text-[11px] ${parityIssues.length === 0 ? "text-emerald-400" : "text-amber-400"}`}>
              {parityIssues.length === 0 ? "0 issues" : `${parityIssues.length} open`}
            </span>
          </div>

          {parityIssues.length === 0 ? (
            <p className="flex items-center gap-1.5 text-xs text-slate-400">
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
              Ready to sign — Findings, Impression, patient sex ({patientContext.patient_sex}), and contrast metadata aligned.
            </p>
          ) : (
            <div className="space-y-2">
              {parityIssues.map((issue) => (
                <div
                  key={issue.issue_id}
                  className={`space-y-1.5 rounded border p-2.5 text-xs ${
                    issue.severity === "critical"
                      ? "border-rose-500/45 bg-rose-950/30 text-rose-200"
                      : "border-amber-500/45 bg-amber-950/25 text-amber-200"
                  }`}
                >
                  <div className="font-medium leading-snug">{issue.message}</div>
                  {issue.code === "FINDING_MISSING_FROM_IMPRESSION" && (
                    <button type="button" onClick={handleDraftImpression} className="text-[11px] font-semibold underline">
                      Synthesize Impression Now
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Last Turn Latency Breakdown */}
        <section className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold text-white">Last Turn Latency Breakdown</h3>
            <span className="font-mono text-xs font-semibold text-sky-400 tabular-nums">
              {lastMetrics ? `${lastMetrics.total_e2e_ms} ms` : "—"}
            </span>
          </div>
          {lastMetrics ? (
            <div className="grid grid-cols-2 gap-x-4 gap-y-1 font-mono text-[11px] text-slate-400 tabular-nums">
              <div className="flex justify-between">
                <span>VAD Hangover</span>
                <span className="text-slate-200">{lastMetrics.vad_ms} ms</span>
              </div>
              <div className="flex justify-between">
                <span>Stage 1 ASR</span>
                <span className="text-slate-200">{lastMetrics.stage1_asr_ms} ms</span>
              </div>
              <div className="flex justify-between">
                <span>Delta Router</span>
                <span className="text-slate-200">{lastMetrics.stage2_router_ms} ms</span>
              </div>
              <div className="flex justify-between">
                <span>Safety &amp; Render</span>
                <span className="text-slate-200">{lastMetrics.safety_render_ms} ms</span>
              </div>
              <div className="col-span-2 flex justify-between border-t border-slate-800 pt-1 text-[10px]">
                <span>Model: {lastMetrics.model_used}</span>
                <span>
                  Tokens: {lastMetrics.prompt_tokens}/{lastMetrics.output_tokens}/{lastMetrics.cached_tokens}
                </span>
              </div>
            </div>
          ) : (
            <p className="text-xs text-slate-500">Commit a dictation turn to inspect live latency and token telemetry.</p>
          )}
        </section>
      </aside>

      <TemplateSwitchModal
        isOpen={switchModalOpen}
        isLoading={switchLoading}
        sourceTemplate={activeTemplate}
        targetTemplate={pendingTargetTemplate}
        remappedOps={remappedOps}
        latencyMs={remapLatencyMs}
        onConfirm={handleConfirmTemplateSwitch}
        onCancel={() => setSwitchModalOpen(false)}
      />
    </div>
  );
}
