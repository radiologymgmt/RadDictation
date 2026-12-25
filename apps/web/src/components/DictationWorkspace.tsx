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
  Layers,
  Link2,
  MessageSquareText,
  Mic,
  MicOff,
  Monitor,
  Plus,
  PlusCircle,
  RefreshCw,
  RotateCcw,
  ScanLine,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Undo2,
  Upload,
  Usb,
  Wifi,
  WifiOff,
  X,
  Zap,
} from "lucide-react";
import {
  apiFetch,
  type LongitudinalDeltaDto,
  type MarkingEventDto,
  type PriorMarkingDto,
  type QAFlagDto,
} from "@/lib/api";
import { BrowserPacsOcrController, type BrowserOcrScanResult, type PhiMaskPreset } from "@/lib/clinical/browserPacsOcr";
import { BrowserSpeechController } from "@/lib/clinical/browserSpeech";
import { DictationWsClient } from "@/lib/clinical/dictationWs";
import {
  ClinicalPcmCapture,
  VAD_THRESHOLDS_MS,
  diagnoseMicrophoneAccess,
  type MicDiagnostic,
  type VadSensitivity,
} from "@/lib/clinical/pcmCapture";
import { parseExamScheduleCsv } from "@/lib/clinical/scheduleCsv";
import { renderPlainTextReport } from "@/lib/clinical/templateRenderer";
import {
  CLINICAL_TEMPLATES,
  DEFAULT_STYLE_PROFILE,
  DEFAULT_VOICE_MACROS,
  buildDefaultFields,
  createDefaultPatientContext,
} from "@/lib/clinical/templates";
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
  PriorComparisonEntry,
  SafetyFlag,
  SessionSyncPayload,
  StyleProfile,
  TranscriptUtterance,
  USDiscrepancyFlag,
  USMeasurementRow,
} from "@/lib/clinical/types";
import { ClinicalHardwareController } from "@/lib/clinical/webHidControls";
import { consumePendingLaunch, loadSavedWorklist, saveWorklist } from "@/lib/clinical/worklistStore";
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

type DrawerPanel = "none" | "pacs_prior" | "log" | "macro_new";
type CenterMode = "structured" | "tiptap";

export function DictationWorkspace({ sessionId }: { sessionId: string }) {
  const { flagsEnv } = useRuntimeFlags();
  const aiOn = Boolean(flagsEnv?.effective_enabled);

  // --- Structured Clinical Dictation State (WS /ws/dictation) ---
  const [wsConnected, setWsConnected] = useState(false);
  const [templateId, setTemplateId] = useState<string>(CLINICAL_TEMPLATES[0].template_id);
  const [styleProfile, setStyleProfile] = useState<StyleProfile>(DEFAULT_STYLE_PROFILE);
  const [webHidSupported, setWebHidSupported] = useState(false);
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
  const [usMeasurements, setUsMeasurements] = useState<USMeasurementRow[]>([]);
  const [usPagesCaptured, setUsPagesCaptured] = useState<number[]>([]);
  const [usTotalPages, setUsTotalPages] = useState<number>(0);
  const [usDiscrepancies, setUsDiscrepancies] = useState<USDiscrepancyFlag[]>([]);
  const [priorComparisons, setPriorComparisons] = useState<PriorComparisonEntry[]>([]);
  const [crossPatientWarning, setCrossPatientWarning] = useState<string | null>(null);
  const [usPasteText, setUsPasteText] = useState("");
  const [draftedImpression, setDraftedImpression] = useState<string | null>(null);
  const [draftEdit, setDraftEdit] = useState("");
  const [canUndo, setCanUndo] = useState(false);
  const [lastMetrics, setLastMetrics] = useState<LatencyMetrics | null>(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // --- Hybrid Speech + 16kHz PCM / VAD / WebHID ---
  const [isRecording, setIsRecording] = useState(false);
  const [isSpeechActive, setIsSpeechActive] = useState(false);
  const [interimSpeech, setInterimSpeech] = useState("");
  const [audioLevel, setAudioLevel] = useState(0);
  const [vadSensitivity, setVadSensitivity] = useState<VadSensitivity>("balanced");
  const [micDiagnostic, setMicDiagnostic] = useState<MicDiagnostic | null>(null);
  const [hidDeviceName, setHidDeviceName] = useState<string | null>(null);
  const [copiedReport, setCopiedReport] = useState(false);

  // --- Worklist (empty by default until CSV uploaded) ---
  const [scheduleItems, setScheduleItems] = useState<ExamScheduleItem[]>([]);
  const [activeScheduleId, setActiveScheduleId] = useState<string | null>(null);

  // --- Dual-Monitor PACS Agent (opt-in) & Markings / Verified Priors ---
  const [loopbackState, setLoopbackState] = useState<LoopbackConnectionState>("offline");
  const [ocrMode, setOcrMode] = useState<"browser" | "desktop_agent">("browser");
  const [browserShareActive, setBrowserShareActive] = useState(false);
  const [browserOcrBusy, setBrowserOcrBusy] = useState(false);
  const [monitorMode, setMonitorMode] = useState<MonitorSelectionMode>("both");
  const [, setDetectedMonitors] = useState<AgentMonitorInfo[]>([
    { monitor_id: "monitor_1", os_index: 1, label: "Monitor 1", left: 0, top: 0, width: 1920, height: 1080, dpi_scale: 1.0, is_primary: true },
    { monitor_id: "monitor_2", os_index: 2, label: "Monitor 2", left: 1920, top: 0, width: 1920, height: 1080, dpi_scale: 1.0, is_primary: false },
  ]);
  const [markings, setMarkings] = useState<MarkingEventDto[]>([]);
  const [priors, setPriors] = useState<PriorMarkingDto[]>([]);
  const [pacsQaFlags, setPacsQaFlags] = useState<QAFlagDto[]>([]);
  const [lastOcrLatencyMs, setLastOcrLatencyMs] = useState<number | null>(null);
  const [selectedMarkingId, setSelectedMarkingId] = useState<string | null>(null);
  const [disambiguationIds, setDisambiguationIds] = useState<string[]>([]);
  const [phiMaskPreset, setPhiMaskPreset] = useState<PhiMaskPreset>("standard_16_9");
  const [maskedPreviewUrl, setMaskedPreviewUrl] = useState<string | null>(null);
  const [statusNote, setStatusNote] = useState<string>("Speak naturally to populate & override template fields");

  // --- Compact Bubble Drawers & Inline Editing ---
  const [openDrawer, setOpenDrawer] = useState<DrawerPanel>("none");
  const [centerMode, setCenterMode] = useState<CenterMode>("structured");
  const [textInput, setTextInput] = useState("");
  const [highlightedUtteranceIds, setHighlightedUtteranceIds] = useState<string[]>([]);
  const [editingFieldId, setEditingFieldId] = useState<string | null>(null);
  const [editingDraft, setEditingDraft] = useState("");

  // Custom voice macro form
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
  const speechRef = useRef<BrowserSpeechController | null>(null);
  const hidRef = useRef<ClinicalHardwareController | null>(null);
  const loopbackRef = useRef<LoopbackAgentClient | null>(null);
  const browserOcrRef = useRef<BrowserPacsOcrController | null>(null);
  const autoStartAttemptedRef = useRef(false);

  const activeTemplate = useMemo(
    () => CLINICAL_TEMPLATES.find((t) => t.template_id === templateId) ?? CLINICAL_TEMPLATES[0],
    [templateId]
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
    () => renderPlainTextReport(activeTemplate, fields, styleProfile, patientContext, criticalComms, priorComparisons),
    [activeTemplate, fields, styleProfile, patientContext, criticalComms, priorComparisons]
  );

  const editor = useEditor({
    immediatelyRender: false,
    extensions: [StarterKit, MeasurementTokenNode, QAWarningMark],
    content: `<p><strong>${CLINICAL_TEMPLATES[0].name}</strong></p><p><strong>FINDINGS:</strong></p>`,
  });

  useEffect(() => {
    setWebHidSupported(ClinicalHardwareController.isSupported());
    try {
      const savedStyle = window.localStorage.getItem("radscribe_active_style_profile");
      if (savedStyle) setStyleProfile(JSON.parse(savedStyle) as StyleProfile);
    } catch {
      // ignore
    }
    const saved = loadSavedWorklist();
    setScheduleItems(saved);
    if (saved.length > 0) setActiveScheduleId(saved[0].schedule_id);
  }, []);

  useEffect(() => {
    if (draftedImpression !== null) setDraftEdit(draftedImpression);
  }, [draftedImpression]);

  useEffect(() => {
    if (!activeTemplate.fields.some((f) => f.field_id === newMacroFieldId)) {
      setNewMacroFieldId(activeTemplate.fields[0]?.field_id ?? "");
    }
  }, [activeTemplate, newMacroFieldId]);

  const runMicCheck = useCallback(async () => {
    const diag = await diagnoseMicrophoneAccess();
    setMicDiagnostic(diag);
    return diag;
  }, []);

  // Hydrate markings & verified priors (GET /api/v1/sessions/{id} auto-provisions seamlessly)
  useEffect(() => {
    const hydrate = async () => {
      try {
        const [verifiedPriors, sessData] = await Promise.all([
          apiFetch<PriorMarkingDto[]>("/api/v1/priors?verified_only=true"),
          apiFetch<{ markings: MarkingEventDto[]; qa_flags: QAFlagDto[] }>(`/api/v1/sessions/${sessionId}`),
        ]);
        setPriors(verifiedPriors);
        setMarkings(sessData.markings || []);
        setPacsQaFlags(sessData.qa_flags || []);
      } catch {
        // Offline safe
      }
    };
    void hydrate();
  }, [sessionId]);

  // Connect structured dictation WebSocket (/ws/dictation via authenticated OIDC proxy)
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
            setTemplateId(pending.templateId);
            setMonitorMode(pending.monitorMode);
            const activeIds =
              pending.monitorMode === "monitor_1"
                ? ["monitor_1"]
                : pending.monitorMode === "monitor_2"
                  ? ["monitor_2"]
                  : ["monitor_1", "monitor_2"];
            loopbackRef.current?.setMonitorSelection(pending.monitorMode, activeIds);
            if (pending.exam) {
              setActiveScheduleId(pending.exam.schedule_id);
              client.selectScheduleExam(pending.exam);
              setStatusNote(`Loaded ${pending.exam.exam_name} — start speaking to populate findings`);
            } else {
              client.resetSession(pending.templateId);
              setStatusNote(`Ready — start speaking to populate & override template fields`);
            }
            client.updateActiveMonitors(activeIds);
            pending.preselectedMacroIds.forEach((mid, idx) => {
              window.setTimeout(() => client.applyMacro(mid), 150 + idx * 120);
            });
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
        setUsMeasurements(payload.usMeasurements || []);
        setUsPagesCaptured(payload.usPagesCaptured || []);
        setUsTotalPages(payload.usTotalPages || 0);
        setUsDiscrepancies(payload.usDiscrepancies || []);
        setPriorComparisons(payload.priorComparisons || []);
        setCrossPatientWarning(payload.crossPatientWarning ?? null);
        setDraftedImpression(payload.draftedImpression ?? null);
        setCanUndo(payload.canUndo);
        setLastMetrics(payload.lastMetrics);
        setIsProcessing(false);
        const latestUtt = payload.utterances[payload.utterances.length - 1];
        if (latestUtt?.command_action === "omitted_non_clinical") {
          setStatusNote(`Ignored non-clinical speech: "${latestUtt.text}"`);
        } else if (payload.draftedImpression) {
          setStatusNote('Impression created from report — review and click "Accept Impression" or say "Accept Impression"');
        } else if (latestUtt?.command_action === "accept_impression") {
          setStatusNote("Impression inserted into report");
        }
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

  const handleSendTextUtterance = useCallback(
    async (text: string, source: "text_input" | "sample_case") => {
      const clean = text.trim();
      if (!clean) return;
      setErrorMessage(null);
      setIsProcessing(true);
      wsRef.current?.sendTextUtterance(clean, source);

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

  // Initialize 16kHz PCM (for Live Cloud STT V2) + Browser Speech API (for instant default dictation)
  const sendUtteranceRef = useRef(handleSendTextUtterance);
  sendUtteranceRef.current = handleSendTextUtterance;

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

    const speech = new BrowserSpeechController({
      onInterim: (txt) => {
        setInterimSpeech(txt);
        setIsSpeechActive(Boolean(txt));
      },
      onFinal: (finalText) => {
        setInterimSpeech("");
        setIsSpeechActive(false);
        void sendUtteranceRef.current(finalText, "text_input");
      },
      onStateChange: (active) => {
        setIsRecording(active);
        if (!active) {
          setIsSpeechActive(false);
          setInterimSpeech("");
        }
      },
      onError: (msg) => setErrorMessage(msg),
    });
    speechRef.current = speech;

    return () => {
      capture.stop();
      speech.stop();
      pcmRef.current = null;
      speechRef.current = null;
    };
  }, []);

  // Auto-enable hands-free dictation on workspace open whenever microphone permission is already granted
  useEffect(() => {
    let cancelled = false;
    const initMic = async () => {
      const diag = await runMicCheck();
      if (cancelled || autoStartAttemptedRef.current) return;
      autoStartAttemptedRef.current = true;
      if (diag.permissionState === "granted" && BrowserSpeechController.isSupported() && !aiOn) {
        const started = speechRef.current?.start();
        if (started) {
          setStatusNote("Live dictation active — speak to populate & override template fields");
        }
      }
    };
    void initMic();
    return () => {
      cancelled = true;
    };
  }, [runMicCheck, aiOn]);

  const handleToggleMic = useCallback(async () => {
    if (isRecording) {
      pcmRef.current?.forceCommit();
      pcmRef.current?.stop();
      speechRef.current?.stop();
      setIsRecording(false);
      setIsSpeechActive(false);
      setAudioLevel(0);
      setInterimSpeech("");
      return;
    }

    setErrorMessage(null);
    // When Global AI is ON, stream 16kHz PCM to Cloud STT V2; in Standby ($0.00 AI), use instant browser speech
    if (aiOn && pcmRef.current) {
      wsRef.current?.clearAudioBuffer();
      pcmRef.current.setSensitivity(vadSensitivity);
      const started = await pcmRef.current.start();
      if (started) {
        setIsRecording(true);
        setStatusNote("Streaming 16kHz PCM (Cloud STT V2 + Vertex Delta Router)");
        void runMicCheck();
      }
    } else if (BrowserSpeechController.isSupported() && speechRef.current) {
      const started = speechRef.current.start();
      if (started) {
        setStatusNote("Live dictation active — speak to populate & override template fields");
        void runMicCheck();
      }
    } else if (pcmRef.current) {
      wsRef.current?.clearAudioBuffer();
      pcmRef.current.setSensitivity(vadSensitivity);
      const started = await pcmRef.current.start();
      if (started) setIsRecording(true);
    }
  }, [isRecording, aiOn, vadSensitivity, runMicCheck]);

  // Opt-in local desktop agent connection (eliminates ws://127.0.0.1:8765 console errors when offline)
  const handleToggleLocalAgent = useCallback(() => {
    if (loopbackRef.current) {
      loopbackRef.current.disconnect();
      loopbackRef.current = null;
      setLoopbackState("offline");
      return;
    }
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
      (state) => {
        setLoopbackState(state);
        if (state === "offline" && loopbackRef.current === client) loopbackRef.current = null;
      },
      (monState) => {
        setMonitorMode(monState.selectionMode);
        if (monState.monitors.length > 0) setDetectedMonitors(monState.monitors);
      }
    );
    loopbackRef.current = client;
    client.connect();
  }, []);

  useEffect(() => {
    browserOcrRef.current = new BrowserPacsOcrController();
    return () => {
      loopbackRef.current?.disconnect();
      loopbackRef.current = null;
      void browserOcrRef.current?.dispose();
      browserOcrRef.current = null;
    };
  }, []);

  const handleBrowserOcrResult = useCallback(
    (res: BrowserOcrScanResult) => {
      setLastOcrLatencyMs(res.ocrLatencyMs);
      if (res.maskedPreviewDataUrl) setMaskedPreviewUrl(res.maskedPreviewDataUrl);
      if (res.isGeLogiqTable) {
        wsRef.current?.ingestUsTable(res.rawText, "ge_logiq_e10_ocr", res.ocrLatencyMs);
        setStatusNote(`In-browser OCR imported GE LOGIQ E10 measurements (${res.ocrLatencyMs} ms)`);
      } else if (res.priorHeaders.length > 0) {
        wsRef.current?.ingestPriorHeaders({
          headers: res.priorHeaders,
          currentStudyDate: new Date().toISOString().slice(0, 10),
          currentExamName: activeTemplate.name,
        });
        setStatusNote(`In-browser OCR added verbatim PACS comparison (${res.ocrLatencyMs} ms)`);
      }
    },
    [activeTemplate.name]
  );

  const handleToggleBrowserPacsOcr = useCallback(async () => {
    const ctrl = browserOcrRef.current;
    if (!ctrl) return;
    if (ctrl.isSharing()) {
      ctrl.stopScreenShare();
      setBrowserShareActive(false);
      setStatusNote("In-browser PACS screen watch stopped");
      return;
    }
    setErrorMessage(null);
    setOcrMode("browser");
    try {
      const ok = await ctrl.startScreenShare(() => setBrowserShareActive(false));
      if (!ok) {
        setErrorMessage("In-browser screen capture is not supported in this browser. Try uploading a screenshot or installing Option 2 Desktop Agent.");
        return;
      }
      setBrowserShareActive(true);
      setBrowserOcrBusy(true);
      setStatusNote("In-browser local OCR active (Zero PHI egress) — scanning PACS display...");
      const first = await ctrl.scanCurrentScreenFrame("browser_share", false);
      setBrowserOcrBusy(false);
      if (first) handleBrowserOcrResult(first);
      ctrl.startAutoWatch(handleBrowserOcrResult, 1800, "browser_share");
    } catch (err) {
      setBrowserOcrBusy(false);
      setBrowserShareActive(false);
      if (err instanceof Error && !err.message.toLowerCase().includes("cancel")) {
        setErrorMessage(err.message);
      }
    }
  }, [handleBrowserOcrResult]);

  const handleUploadUsScreenshot = useCallback(
    async (e: ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0];
      const ctrl = browserOcrRef.current;
      if (!file || !ctrl) return;
      setBrowserOcrBusy(true);
      setStatusNote("Masking PHI banners & running local WebAssembly OCR in-browser...");
      try {
        const res = await ctrl.scanImageFile(file, "uploaded_screenshot");
        if (res) {
          handleBrowserOcrResult(res);
          if (!res.isGeLogiqTable && res.priorHeaders.length === 0) {
            setUsPasteText(res.rawText);
            setStatusNote(`Local OCR extracted text (${res.ocrLatencyMs} ms) — review or click Import GE Table`);
          }
        }
      } catch (err) {
        setErrorMessage(err instanceof Error ? err.message : "Local screenshot OCR failed");
      } finally {
        setBrowserOcrBusy(false);
        e.target.value = "";
      }
    },
    [handleBrowserOcrResult]
  );

  const handleSelectMonitorMode = (mode: MonitorSelectionMode) => {
    setMonitorMode(mode);
    const activeIds =
      mode === "monitor_1" ? ["monitor_1"] : mode === "monitor_2" ? ["monitor_2"] : ["monitor_1", "monitor_2"];
    loopbackRef.current?.setMonitorSelection(mode, activeIds);
    wsRef.current?.updateActiveMonitors(activeIds);
  };

  const handleDraftImpression = useCallback(() => {
    setErrorMessage(null);
    setIsProcessing(true);
    wsRef.current?.draftImpression();
  }, []);

  const handleCopyReport = useCallback(async () => {
    await navigator.clipboard.writeText(plainText);
    setCopiedReport(true);
    window.setTimeout(() => setCopiedReport(false), 1800);
    // Record de-identified sign-off diff for Weekly / Monthly / Quarterly rule review (non-blocking)
    const initialMap: Record<string, string> = {};
    const finalMap: Record<string, string> = {};
    for (const f of activeTemplate.fields) {
      initialMap[f.field_id] = f.default_normal;
      finalMap[f.field_id] = fields[f.field_id]?.text ?? f.default_normal;
    }
    void apiFetch("/api/v1/learning/diffs", {
      method: "POST",
      body: JSON.stringify({
        session_id: sessionId,
        template_id: activeTemplate.template_id,
        modality: activeTemplate.modality,
        initial_fields: initialMap,
        final_fields: finalMap,
      }),
    }).catch(() => {});
  }, [plainText, activeTemplate, fields, sessionId]);

  // WebHID Hardware & Clinical Keyboard Hotkeys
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

  const handleSelectScheduleExam = (exam: ExamScheduleItem) => {
    setActiveScheduleId(exam.schedule_id);
    setErrorMessage(null);
    wsRef.current?.selectScheduleExam(exam);
  };

  const handleCsvFileChange = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const { items } = parseExamScheduleCsv(await file.text());
    if (items.length > 0) {
      setScheduleItems(items);
      saveWorklist(items);
      handleSelectScheduleExam(items[0]);
    }
    e.target.value = "";
  };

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
      setStatusNote(`Ignored ${monitorId} capture (active mode: ${monitorMode}).`);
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
      display_label: monitorId === "monitor_1" ? "Monitor 1" : "Monitor 2",
      quadrant: side === "right" ? "top_left" : "bottom_left",
      primitive_type: "linear_caliper",
      measurement: { raw_text: `${mm.toFixed(1)} mm`, display_value: mm, display_unit: "mm", canonical_mm: mm, confidence: 0.99 },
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

  const handleSubmitText = (e: FormEvent) => {
    e.preventDefault();
    if (!textInput.trim()) return;
    void handleSendTextUtterance(textInput, "text_input");
    setTextInput("");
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
    setOpenDrawer("none");
  };

  const pendingPacsFlags = useMemo(() => pacsQaFlags.filter((f) => f.resolution === "pending"), [pacsQaFlags]);
  const micBlocked =
    micDiagnostic !== null &&
    micDiagnostic.state !== "ready" &&
    micDiagnostic.state !== "granted" &&
    micDiagnostic.state !== "prompt";

  return (
    <div className="w-full space-y-3 px-3 py-3 lg:px-5">
      {/* FULL-WIDTH COMPACT BUBBLE CONTROL STRIP */}
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-800 bg-slate-900/75 px-3 py-2">
        {/* Back to Worklist + Template Bubble */}
        <Link
          href="/"
          className="inline-flex h-8 items-center gap-1 rounded-full border border-slate-700 bg-slate-950 px-3 text-xs font-medium text-slate-300 hover:border-sky-500/50 hover:text-white"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Worklist
        </Link>

        <select
          aria-label="Base template"
          value={activeTemplate.template_id}
          onChange={(e) => void handleSelectTemplate(e.target.value)}
          className="h-8 max-w-[300px] truncate rounded-full border border-slate-700 bg-slate-950 px-3 text-xs font-semibold text-white focus:border-sky-500 focus:outline-none"
        >
          {CLINICAL_TEMPLATES.map((t) => (
            <option key={t.template_id} value={t.template_id}>
              {t.name}
            </option>
          ))}
        </select>

        {scheduleItems.length > 0 && (
          <select
            aria-label="Scheduled exam"
            value={activeScheduleId ?? ""}
            onChange={(e) => {
              const found = scheduleItems.find((item) => item.schedule_id === e.target.value);
              if (found) handleSelectScheduleExam(found);
            }}
            className="h-8 max-w-[200px] truncate rounded-full border border-slate-700 bg-slate-950 px-3 text-xs text-sky-300"
          >
            {scheduleItems.map((exam) => (
              <option key={exam.schedule_id} value={exam.schedule_id}>
                {exam.scheduled_time} · {exam.accession_number}
              </option>
            ))}
          </select>
        )}

        {/* MIC BUBBLE SELECTOR */}
        <div className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-950 p-0.5">
          <button
            type="button"
            onClick={() => void handleToggleMic()}
            className={`inline-flex h-7 items-center gap-1.5 rounded-full px-3 text-xs font-semibold transition ${
              isRecording
                ? "bg-rose-600 text-white hover:bg-rose-500"
                : "bg-sky-600 text-white hover:bg-sky-500"
            }`}
          >
            {isRecording ? (
              <>
                <span className={`h-2 w-2 rounded-full ${isSpeechActive ? "bg-emerald-300 animate-ping" : "bg-white"}`} />
                <MicOff className="h-3.5 w-3.5" />
                <span>Listening (F9)</span>
              </>
            ) : (
              <>
                <Mic className="h-3.5 w-3.5" />
                <span>Dictate (F9)</span>
              </>
            )}
          </button>

          {aiOn && (
            <div className="hidden items-center gap-0.5 pr-1 sm:flex">
              {(["fast", "balanced", "deliberate"] as VadSensitivity[]).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => {
                    setVadSensitivity(mode);
                    pcmRef.current?.setSensitivity(mode);
                  }}
                  title={`VAD hangover ${VAD_THRESHOLDS_MS[mode]}ms`}
                  className={`rounded-full px-2 py-0.5 text-[10px] font-medium capitalize ${
                    vadSensitivity === mode ? "bg-slate-800 text-sky-300" : "text-slate-500 hover:text-slate-300"
                  }`}
                >
                  {mode[0].toUpperCase()}
                </button>
              ))}
            </div>
          )}

          {webHidSupported && (
            <button
              type="button"
              onClick={() => void hidRef.current?.connectHidDevice()}
              title={hidDeviceName ? `USB Paired: ${hidDeviceName}` : "Connect USB Mic / Foot Pedal"}
              className={`inline-flex h-7 items-center gap-1 rounded-full px-2 text-[11px] ${
                hidDeviceName ? "bg-emerald-500/20 text-emerald-300" : "text-slate-400 hover:text-white"
              }`}
            >
              <Usb className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        {/* DIAGNOSTIC DISPLAYS BUBBLE SELECTOR */}
        <div className="inline-flex items-center gap-0.5 rounded-full border border-slate-700 bg-slate-950 p-0.5 text-[11px]">
          <span className="inline-flex items-center gap-1 pl-2 pr-1 text-slate-400">
            <Monitor className="h-3.5 w-3.5 text-sky-400" />
          </span>
          {(
            [
              { id: "monitor_1", label: "Mon 1" },
              { id: "monitor_2", label: "Mon 2" },
              { id: "both", label: "Both" },
            ] as const
          ).map((opt) => (
            <button
              key={opt.id}
              type="button"
              onClick={() => handleSelectMonitorMode(opt.id)}
              className={`h-7 rounded-full px-2.5 font-semibold transition ${
                monitorMode === opt.id ? "bg-sky-600 text-white" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              {opt.label}
            </button>
          ))}
          <button
            type="button"
            onClick={() => void handleToggleBrowserPacsOcr()}
            title="Option 1 (Default): Zero-install in-browser local OCR on shared PACS display (PHI masked locally)"
            className={`ml-0.5 inline-flex h-7 items-center gap-1 rounded-full px-2.5 text-[10px] font-semibold transition ${
              browserShareActive
                ? "bg-cyan-600 text-white hover:bg-cyan-500"
                : "border border-cyan-500/35 bg-cyan-500/10 text-cyan-200 hover:bg-cyan-500/20"
            }`}
          >
            <ScanLine className={`h-3 w-3 ${browserOcrBusy ? "animate-pulse" : ""}`} />
            <span>{browserShareActive ? (browserOcrBusy ? "Scanning..." : "Browser OCR") : "Scan PACS"}</span>
          </button>
          <button
            type="button"
            onClick={() => {
              setOcrMode("desktop_agent");
              handleToggleLocalAgent();
            }}
            title="Option 2 (Optional): Connect installed Windows Local OCR Agent (ws://127.0.0.1:8765/ws)"
            className={`ml-0.5 inline-flex h-7 items-center gap-1 rounded-full px-2 text-[10px] font-medium ${
              loopbackState === "connected"
                ? "bg-emerald-500/20 text-emerald-300"
                : ocrMode === "desktop_agent"
                  ? "bg-slate-800 text-sky-300"
                  : "text-slate-400 hover:bg-slate-800 hover:text-white"
            }`}
          >
            {loopbackState === "connected" ? <Wifi className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}
            <span>{loopbackState === "connected" ? (lastOcrLatencyMs ? `${lastOcrLatencyMs.toFixed(0)}ms` : "Agent Live") : "Desktop"}</span>
          </button>
        </div>

        {/* PACS & PRIOR BUBBLE + LOG BUBBLE */}
        <button
          type="button"
          onClick={() => setOpenDrawer(openDrawer === "pacs_prior" ? "none" : "pacs_prior")}
          className={`inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-xs font-medium transition ${
            openDrawer === "pacs_prior"
              ? "border-sky-500 bg-sky-600/20 text-sky-200"
              : "border-slate-700 bg-slate-950 text-slate-300 hover:border-slate-600 hover:text-white"
          }`}
        >
          <Layers className="h-3.5 w-3.5 text-amber-400" />
          <span>PACS &amp; Prior</span>
          <span className="rounded-full bg-slate-800 px-1.5 py-0.2 font-mono text-[10px] text-slate-300">
            {markings.length + priors.length}
          </span>
        </button>

        <button
          type="button"
          onClick={() => setOpenDrawer(openDrawer === "log" ? "none" : "log")}
          className={`inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-xs font-medium transition ${
            openDrawer === "log"
              ? "border-sky-500 bg-sky-600/20 text-sky-200"
              : "border-slate-700 bg-slate-950 text-slate-300 hover:border-slate-600 hover:text-white"
          }`}
        >
          <MessageSquareText className="h-3.5 w-3.5 text-sky-400" />
          <span>Log ({utterances.length})</span>
        </button>

        {/* Inline Dictation / Command Input */}
        <form onSubmit={handleSubmitText} className="flex min-w-[220px] flex-1 items-center gap-1">
          <input
            type="text"
            value={textInput}
            onChange={(e) => setTextInput(e.target.value)}
            placeholder={
              interimSpeech
                ? `Hearing: "${interimSpeech}"`
                : 'Speak or type finding (e.g. "Cholelithiasis. Right renal cyst 1.4 cm.")'
            }
            className="h-8 min-w-0 flex-1 rounded-full border border-slate-700 bg-slate-950 px-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={!textInput.trim() || isProcessing}
            aria-label="Send utterance"
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-100 text-slate-900 disabled:opacity-40"
          >
            <Send className="h-3.5 w-3.5" />
          </button>
        </form>

        {/* Compact Status Dot */}
        <span className="hidden items-center gap-1.5 font-mono text-[11px] text-slate-400 xl:inline-flex">
          <span className={`h-2 w-2 rounded-full ${wsConnected ? "bg-emerald-400" : "bg-amber-400"}`} />
          {wsConnected ? "Live Sync" : "Reconnecting"}
        </span>
      </div>

      {/* LIVE INTERIM SPEECH BAR (when speaking) */}
      {(interimSpeech || (isRecording && audioLevel > 0.01)) && (
        <div className="flex items-center justify-between gap-3 rounded-lg border border-sky-500/40 bg-sky-950/35 px-3.5 py-2 text-xs text-sky-100">
          <div className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
            <span className="font-semibold text-sky-300">Live Dictation:</span>
            <span className="italic">{interimSpeech || "Listening..."}</span>
          </div>
          <span className="font-mono text-[10px] text-sky-300/80">Auto-routes &amp; overrides matching field on pause</span>
        </div>
      )}

      {/* MIC DIAGNOSTIC ALERT (only if blocked) */}
      {micBlocked && micDiagnostic && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-500/40 bg-amber-950/30 px-3.5 py-2 text-xs text-amber-100">
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-amber-400" />
            <span className="font-semibold">{micDiagnostic.title}:</span>
            <span className="opacity-90">{micDiagnostic.remedy}</span>
          </div>
          <button type="button" onClick={() => void runMicCheck()} className="inline-flex items-center gap-1 text-xs underline">
            <RefreshCw className="h-3 w-3" />
            Re-check
          </button>
        </div>
      )}

      {/* EXPANDABLE COMPACT DRAWER (PACS & Prior | Transcript Log | New Macro) */}
      {openDrawer !== "none" && (
        <section className="rounded-xl border border-slate-700 bg-slate-900/95 p-4 shadow-xl">
          <div className="mb-3 flex items-center justify-between border-b border-slate-800 pb-2">
            <h2 className="text-xs font-bold uppercase tracking-wider text-sky-300">
              {openDrawer === "pacs_prior"
                ? "PACS Markings, Verified Priors & Patient Demographics"
                : openDrawer === "log"
                  ? `Verbatim Dictation Log (${utterances.length})`
                  : "Create Custom Sub-Template / Macro"}
            </h2>
            <button
              type="button"
              onClick={() => setOpenDrawer("none")}
              className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          {openDrawer === "pacs_prior" && (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              {/* Demographics & CSV Upload */}
              <div className="space-y-2.5 rounded-lg border border-slate-800 bg-slate-950 p-3">
                <div className="text-[11px] font-semibold text-slate-300">Patient Context &amp; Worklist</div>
                <div className="flex items-center gap-2">
                  <div className="grid grid-cols-3 gap-0.5 rounded border border-slate-800 bg-slate-900 p-0.5">
                    {(["F", "M", "U"] as const).map((sex) => (
                      <button
                        key={sex}
                        type="button"
                        onClick={() => wsRef.current?.updatePatientContext({ patient_sex: sex })}
                        className={`rounded px-2 py-0.5 text-[11px] font-semibold ${
                          patientContext.patient_sex === sex ? "bg-sky-600 text-white" : "text-slate-400"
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
                    className="h-7 w-16 rounded border border-slate-700 bg-slate-900 px-2 font-mono text-xs text-white"
                  />
                  <label className="ml-auto inline-flex cursor-pointer items-center gap-1.5 text-[11px] text-slate-300">
                    <input
                      type="checkbox"
                      checked={patientContext.comparison_enabled}
                      onChange={(e) => wsRef.current?.updatePatientContext({ comparison_enabled: e.target.checked })}
                    />
                    Prior Cmp
                  </label>
                </div>
                <label className="inline-flex h-8 w-full cursor-pointer items-center justify-center gap-1.5 rounded border border-sky-500/40 bg-sky-600/15 text-xs font-medium text-sky-300 hover:bg-sky-600/25">
                  <Upload className="h-3.5 w-3.5" />
                  Upload Worklist CSV
                  <input type="file" accept=".csv,text/csv" onChange={(e) => void handleCsvFileChange(e)} className="sr-only" />
                </label>
              </div>

              {/* Dual-Monitor PACS Calipers */}
              <div className="space-y-2 rounded-lg border border-slate-800 bg-slate-950 p-3">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-semibold text-slate-300">Captured PACS Markings ({markings.length})</span>
                  <div className="flex gap-1">
                    <button
                      type="button"
                      onClick={() => void simulateLocalCaliperCapture("Liver lesion", 22.0, 802, 34, "right", "monitor_1")}
                      className="inline-flex items-center gap-0.5 rounded border border-slate-700 px-1.5 py-0.5 text-[10px] text-amber-300 hover:bg-slate-800"
                    >
                      <PlusCircle className="h-2.5 w-2.5" />
                      M1
                    </button>
                    <button
                      type="button"
                      onClick={() => void simulateLocalCaliperCapture("Right renal AML", 14.0, 801, 42, "right", "monitor_2")}
                      className="inline-flex items-center gap-0.5 rounded border border-slate-700 px-1.5 py-0.5 text-[10px] text-cyan-300 hover:bg-slate-800"
                    >
                      <PlusCircle className="h-2.5 w-2.5" />
                      M2
                    </button>
                  </div>
                </div>
                <div className="max-h-32 space-y-1.5 overflow-y-auto">
                  {markings.length === 0 ? (
                    <p className="py-3 text-center text-[11px] text-slate-500">No calipers captured yet.</p>
                  ) : (
                    markings.map((m) => (
                      <div
                        key={m.marking_id}
                        onClick={() => setSelectedMarkingId(m.marking_id)}
                        className={`flex cursor-pointer items-center justify-between rounded border px-2 py-1.5 text-[11px] ${
                          selectedMarkingId === m.marking_id ? "border-sky-500 bg-sky-500/10" : "border-slate-800 bg-slate-900"
                        }`}
                      >
                        <div>
                          <span className="font-mono font-bold text-amber-300">{m.measurement?.raw_text || m.user_label}</span>
                          <span className="ml-2 text-[10px] text-slate-400">
                            Se {m.hud.series_number ?? "?"}, Im {m.hud.image_number ?? "?"} · {m.monitor_id || "monitor_1"}
                          </span>
                        </div>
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
                    ))
                  )}
                </div>
              </div>

              {/* Verified Priors */}
              <div className="space-y-2 rounded-lg border border-slate-800 bg-slate-950 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] font-semibold text-slate-300">
                    GE LOGIQ E10 Parser &amp; Priors ({usMeasurements.length} US · {priorComparisons.length} Cmp)
                  </span>
                  <div className="flex items-center gap-1.5">
                    <select
                      aria-label="Monitor PHI mask preset"
                      value={phiMaskPreset}
                      onChange={(e) => {
                        const preset = e.target.value as PhiMaskPreset;
                        setPhiMaskPreset(preset);
                        browserOcrRef.current?.setMaskPreset(preset);
                      }}
                      title="Calibrate local PHI blackout boxes to match your reading room display resolution"
                      className="rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-[10px] text-slate-200"
                    >
                      <option value="standard_16_9">PHI Mask: 16:9 Widescreen</option>
                      <option value="portrait_3mp_5mp">PHI Mask: 3MP/5MP Portrait</option>
                      <option value="ultrawide_4k">PHI Mask: 4K / Dual Split</option>
                    </select>
                    <button
                      type="button"
                      onClick={() => wsRef.current?.comparePriorLesion()}
                      className="inline-flex items-center gap-1 rounded border border-slate-700 px-2 py-0.5 text-[10px] text-sky-300 hover:bg-slate-800"
                    >
                      <GitCompareArrows className="h-3 w-3" />
                      Compare
                    </button>
                  </div>
                </div>
                <textarea
                  rows={2}
                  value={usPasteText}
                  onChange={(e) => setUsPasteText(e.target.value)}
                  placeholder="Paste GE LOGIQ E10 B-Mode / Doppler table or Sonographer Worksheet text..."
                  className="w-full rounded border border-slate-700 bg-slate-900 p-1.5 font-mono text-[10px] text-slate-200 placeholder:text-slate-500"
                />
                <div className="flex flex-wrap gap-1.5">
                  <label className="inline-flex cursor-pointer items-center gap-1 rounded border border-cyan-500/40 bg-cyan-500/10 px-2 py-1 text-[10px] font-semibold text-cyan-200 hover:bg-cyan-500/20">
                    <ScanLine className="h-3 w-3" />
                    <span>{browserOcrBusy ? "Running OCR..." : "OCR Screenshot (Local)"}</span>
                    <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => void handleUploadUsScreenshot(e)} className="sr-only" />
                  </label>
                  <button
                    type="button"
                    disabled={!usPasteText.trim()}
                    onClick={() => {
                      wsRef.current?.ingestUsTable(usPasteText, "ge_logiq_e10_ocr", 285);
                      setUsPasteText("");
                    }}
                    className="rounded bg-sky-600 px-2 py-1 text-[10px] font-semibold text-white hover:bg-sky-500 disabled:opacity-40"
                  >
                    Import GE Table
                  </button>
                  <button
                    type="button"
                    disabled={!usPasteText.trim()}
                    onClick={() => {
                      wsRef.current?.ingestUsTable(usPasteText, "tech_worksheet", 120);
                      setUsPasteText("");
                    }}
                    className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-1 text-[10px] font-semibold text-amber-200 hover:bg-amber-500/20 disabled:opacity-40"
                  >
                    Cross-Check Worksheet
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      wsRef.current?.ingestPriorHeaders({
                        headers: [
                          { exam_name: "US ABD COMPLETE", date_of_service: "09/18/2025", modality: "US", monitor_id: "monitor_2" },
                          { exam_name: "CT ABDOMEN PELVIS W CONTRAST", date_of_service: "06/14/2025", modality: "CT", monitor_id: "monitor_2" },
                        ],
                        currentStudyDate: "12/22/2026",
                        currentExamName: activeTemplate.name,
                      })
                    }
                    className="rounded border border-emerald-500/40 bg-emerald-500/10 px-2 py-1 text-[10px] font-semibold text-emerald-200 hover:bg-emerald-500/20"
                  >
                    Scan Prior HUD
                  </button>
                  <a
                    href="/api/v1/agent/installer/windows"
                    download="RadDictation-OCR-Agent-Install.cmd"
                    className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-900 px-2 py-1 text-[10px] font-medium text-slate-300 hover:border-sky-500/50 hover:text-white"
                    title="Option 2: Download 1-click pre-paired Windows Local OCR Agent installer (per-user, no Admin UAC)"
                  >
                    <Download className="h-3 w-3" />
                    Install Desktop Agent
                  </a>
                </div>
                {maskedPreviewUrl && (
                  <div className="flex items-center gap-2 rounded border border-emerald-500/30 bg-emerald-500/5 p-1.5">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={maskedPreviewUrl}
                      alt="Locally masked PACS frame preview"
                      className="h-12 w-20 rounded border border-slate-700 object-cover"
                    />
                    <div className="min-w-0 flex-1 text-[10px] text-emerald-200">
                      <div className="font-semibold">Local PHI Blackout Verified (Never Transmitted)</div>
                      <div className="text-slate-400">
                        Top-center GE LOGIQ &amp; top-right PACS banners masked using{" "}
                        <span className="font-mono text-slate-200">{phiMaskPreset}</span>.
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => setMaskedPreviewUrl(null)}
                      className="rounded p-1 text-slate-400 hover:text-white"
                      title="Dismiss local preview"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                )}
                <div className="max-h-24 space-y-1 overflow-y-auto border-t border-slate-800 pt-1.5">
                  {priors.length === 0 ? (
                    <p className="py-1 text-center text-[10px] text-slate-500">No verified prior markings indexed.</p>
                  ) : (
                    priors.map((p) => (
                      <div key={p.prior_marking_id} className="flex items-center justify-between rounded border border-slate-800 bg-slate-900 px-2 py-1 text-[10px]">
                        <div className="min-w-0">
                          <div className="truncate text-cyan-300">{p.user_label || p.anatomy_section}</div>
                          <div className="font-mono text-[10px] text-slate-400">
                            {p.measurement.raw_text} · {p.study_date}
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => void handleLinkPrior(p)}
                          className="inline-flex shrink-0 items-center gap-1 rounded border border-sky-500/40 bg-sky-600/15 px-2 py-0.5 text-[10px] text-sky-300"
                        >
                          <Link2 className="h-3 w-3" />
                          Link
                        </button>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          )}

          {openDrawer === "log" && (
            <div className="grid max-h-48 grid-cols-1 gap-2 overflow-y-auto md:grid-cols-2 lg:grid-cols-3">
              {utterances.length === 0 ? (
                <p className="col-span-full py-4 text-center text-xs text-slate-500">No dictation turns yet.</p>
              ) : (
                utterances.map((u) => {
                  const isHighlighted = highlightedUtteranceIds.includes(u.utterance_id);
                  return (
                    <div
                      key={u.utterance_id}
                      className={`rounded border p-2.5 text-xs ${
                        u.command_action === "omitted_non_clinical"
                          ? "border-slate-800/70 bg-slate-950/60 opacity-65"
                          : isHighlighted
                            ? "border-sky-500 bg-sky-500/15"
                            : "border-slate-800 bg-slate-950"
                      }`}
                    >
                      <p className="text-slate-200">&quot;{u.text}&quot;</p>
                      <div className="mt-1 flex justify-between font-mono text-[10px] text-slate-500">
                        <span>
                          {u.command_action === "omitted_non_clinical"
                            ? "Omitted · Non-clinical"
                            : u.is_fast_command
                              ? `Cmd · ${u.command_action}`
                              : u.source}
                        </span>
                        <span>{u.total_ms} ms</span>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          )}

          {openDrawer === "macro_new" && (
            <form onSubmit={handleCreateCustomMacro} className="grid grid-cols-1 gap-2.5 md:grid-cols-4">
              <input
                type="text"
                value={newMacroTrigger}
                onChange={(e) => setNewMacroTrigger(e.target.value)}
                placeholder='Spoken trigger e.g. "hemangioma"'
                className="h-9 rounded border border-slate-700 bg-slate-950 px-3 text-xs text-white"
              />
              <input
                type="text"
                value={newMacroLabel}
                onChange={(e) => setNewMacroLabel(e.target.value)}
                placeholder="Bubble label"
                className="h-9 rounded border border-slate-700 bg-slate-950 px-3 text-xs text-white"
              />
              <select
                value={newMacroFieldId}
                onChange={(e) => setNewMacroFieldId(e.target.value)}
                className="h-9 rounded border border-slate-700 bg-slate-950 px-3 text-xs text-white"
              >
                {activeTemplate.fields.map((f) => (
                  <option key={f.field_id} value={f.field_id}>
                    {f.label}
                  </option>
                ))}
              </select>
              <button type="submit" className="h-9 rounded bg-sky-600 text-xs font-semibold text-white hover:bg-sky-500">
                Save Sub-Template
              </button>
              <textarea
                rows={2}
                value={newMacroText}
                onChange={(e) => setNewMacroText(e.target.value)}
                placeholder="Replacement text for this section..."
                className="rounded border border-slate-700 bg-slate-950 p-2.5 text-xs text-white md:col-span-4"
              />
            </form>
          )}
        </section>
      )}

      {/* SLIM SUB-TEMPLATES & MACROS BUBBLE BAR */}
      <div className="flex flex-wrap items-center gap-1.5 rounded-xl border border-slate-800 bg-slate-900/50 px-3 py-2">
        <span className="mr-1 inline-flex items-center gap-1 text-[11px] font-semibold text-slate-400">
          <Zap className="h-3.5 w-3.5 text-sky-400" />
          Sub-Templates:
        </span>
        {visibleMacros.map((macro) => {
          const wasApplied = appliedMacroLabels.includes(macro.label);
          return (
            <button
              key={macro.macro_id}
              type="button"
              onClick={() => wsRef.current?.applyMacro(macro.macro_id)}
              title={`Click or say "${macro.trigger_phrase}"`}
              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition ${
                wasApplied
                  ? "border-emerald-500/50 bg-emerald-500/15 text-emerald-200"
                  : "border-slate-700 bg-slate-950 text-slate-200 hover:border-sky-500/60 hover:text-sky-200"
              }`}
            >
              {wasApplied && <Check className="h-3 w-3 text-emerald-400" />}
              <span>{macro.label}</span>
            </button>
          );
        })}
        <button
          type="button"
          onClick={() => setOpenDrawer(openDrawer === "macro_new" ? "none" : "macro_new")}
          className="ml-auto inline-flex items-center gap-1 rounded-full border border-dashed border-slate-700 px-2.5 py-0.5 text-[11px] text-sky-400 hover:border-sky-500"
        >
          <Plus className="h-3 w-3" />
          New
        </button>
      </div>

      {/* FULL-WIDTH 2-COLUMN ACTIVE REPORT WORKSPACE (7 cols Editor + 5 cols Live RIS Report) */}
      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-12">
        {/* LEFT / PRIMARY (7 cols): Spacious Active Structured Report */}
        <main className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
            <div>
              <h1 className="text-base font-bold text-white">{activeTemplate.name}</h1>
              <p className="text-xs text-slate-400">
                {patientContext.accession_number} · {patientContext.patient_sex} {patientContext.patient_age}y ·{" "}
                {isProcessing ? "Routing dictation..." : statusNote}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              <div className="inline-flex rounded-full border border-slate-800 bg-slate-950 p-0.5 text-[11px]">
                <button
                  type="button"
                  onClick={() => setCenterMode("structured")}
                  className={`rounded-full px-2.5 py-1 font-semibold ${centerMode === "structured" ? "bg-slate-800 text-white" : "text-slate-400"}`}
                >
                  Structured
                </button>
                <button
                  type="button"
                  onClick={() => setCenterMode("tiptap")}
                  className={`rounded-full px-2.5 py-1 font-semibold ${centerMode === "tiptap" ? "bg-slate-800 text-white" : "text-slate-400"}`}
                >
                  TipTap
                </button>
              </div>
              <button
                type="button"
                disabled={!canUndo}
                onClick={() => wsRef.current?.undoLast()}
                className="inline-flex h-8 items-center gap-1 rounded-full border border-slate-700 px-2.5 text-xs font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-40"
              >
                <Undo2 className="h-3.5 w-3.5" />
                Scratch (F8)
              </button>
              <button
                type="button"
                onClick={() => void handleSendTextUtterance("insert normal", "text_input")}
                className="inline-flex h-8 items-center gap-1 rounded-full border border-slate-700 px-2.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
              >
                <CheckSquare className="h-3.5 w-3.5" />
                Normal
              </button>
              <button
                type="button"
                disabled={isProcessing}
                onClick={handleDraftImpression}
                className="inline-flex h-8 items-center gap-1 rounded-full bg-sky-600 px-3 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
              >
                <Sparkles className="h-3.5 w-3.5" />
                Draft Imp (F10)
              </button>
              <button
                type="button"
                onClick={() => wsRef.current?.resetSession(activeTemplate.template_id)}
                aria-label="Reset report"
                className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-slate-700 text-slate-300 hover:bg-slate-800"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          {errorMessage && !micBlocked && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-950/35 p-3 text-xs text-rose-200">{errorMessage}</div>
          )}

          <SafetyAlertBanner
            flags={safetyFlags}
            onResolve={(flagId, action) => wsRef.current?.resolveSafetyFlag(flagId, action)}
            onLogCriticalComm={(to, method) => wsRef.current?.logCriticalCommunication(to, method)}
          />

          {/* Cross-Patient Safety Guard Warning (Local Monitor Hash Mismatch) */}
          {crossPatientWarning && (
            <div className="flex items-center gap-2 rounded-lg border border-rose-500/50 bg-rose-950/35 px-3 py-2 text-xs text-rose-200">
              <ShieldAlert className="h-4 w-4 shrink-0 text-rose-400" />
              <span>{crossPatientWarning}</span>
            </div>
          )}

          {/* GE LOGIQ E10 Multi-Page Status & Verbatim PACS Comparison Chips */}
          {(activeTemplate.auto_viewport_ocr || priorComparisons.length > 0) && (
            <div className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-2 text-[11px]">
              {activeTemplate.auto_viewport_ocr && (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-500/40 bg-cyan-500/10 px-2.5 py-0.5 font-semibold text-cyan-300">
                  <Sparkles className="h-3 w-3" />
                  GE LOGIQ E10 Auto-OCR
                  {usTotalPages > 0 && ` · Page ${usPagesCaptured.join(",")}/${usTotalPages}`}
                </span>
              )}
              {priorComparisons.length > 0 && (
                <>
                  <span className="font-semibold text-slate-400">COMPARISON:</span>
                  {priorComparisons.map((cmp) => (
                    <button
                      key={cmp.comparison_id}
                      type="button"
                      onClick={() => wsRef.current?.togglePriorComparison(cmp.comparison_id, !cmp.included)}
                      title={cmp.included ? "Click to exclude from COMPARISON" : "Click to re-include in COMPARISON"}
                      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition ${
                        cmp.included
                          ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-200 hover:bg-emerald-500/25"
                          : "border-slate-700 bg-slate-900 text-slate-500 line-through"
                      }`}
                    >
                      <span>
                        {cmp.exam_name} · {cmp.date_of_service}
                      </span>
                      <X className="h-3 w-3 opacity-70" />
                    </button>
                  ))}
                </>
              )}
            </div>
          )}

          {/* GE LOGIQ E10 Ellipsoid Math & Tech Worksheet Discrepancy Flags */}
          {usDiscrepancies.filter((d) => !d.resolved).length > 0 && (
            <div className="space-y-1.5">
              {usDiscrepancies
                .filter((d) => !d.resolved)
                .map((d) => (
                  <div
                    key={d.flag_id}
                    className="flex items-center justify-between gap-2 rounded-lg border border-amber-500/50 bg-amber-950/30 p-2.5 text-xs text-amber-200"
                  >
                    <div className="flex items-start gap-2">
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                      <span>{d.message}</span>
                    </div>
                    <button
                      type="button"
                      onClick={() => wsRef.current?.resolveUsDiscrepancy(d.flag_id)}
                      className="shrink-0 rounded border border-amber-500/40 bg-slate-900 px-2 py-1 text-[11px] font-semibold text-amber-200 hover:bg-slate-800"
                    >
                      Verify
                    </button>
                  </div>
                ))}
            </div>
          )}

          {disambiguationIds.length > 1 && (
            <div className="rounded-lg border border-sky-500/40 bg-sky-500/10 p-3 text-xs">
              <p className="font-semibold text-sky-200">Multiple unlinked calipers detected. Select marking:</p>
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
            <div className="space-y-1.5">
              {pendingPacsFlags.map((flag) => (
                <div key={flag.flag_id} className="flex items-center justify-between gap-2 rounded-lg border border-amber-500/45 bg-amber-950/25 p-2.5 text-xs text-amber-200">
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

          {draftedImpression !== null && (
            <div className="space-y-2 rounded-lg border border-sky-500/45 bg-sky-950/30 p-3.5">
              <div className="flex items-center justify-between text-xs">
                <span className="inline-flex items-center gap-1.5 font-semibold text-sky-100">
                  <Sparkles className="h-3.5 w-3.5 text-sky-400" />
                  Synthesized Impression Draft (Verify before inserting)
                </span>
              </div>
              <textarea
                rows={3}
                value={draftEdit}
                onChange={(e) => setDraftEdit(e.target.value)}
                className="w-full rounded border border-sky-500/35 bg-slate-950 p-2.5 text-xs leading-relaxed text-slate-100"
              />
              <div className="flex justify-end gap-2">
                <button type="button" onClick={() => wsRef.current?.dismissDraftedImpression()} className="h-7 rounded border border-slate-700 px-2.5 text-xs text-slate-300">
                  Dismiss
                </button>
                <button type="button" onClick={() => wsRef.current?.applyDraftedImpression(draftEdit)} className="h-7 rounded bg-sky-600 px-3 text-xs font-semibold text-white">
                  Accept Impression
                </button>
              </div>
            </div>
          )}

          {guidelines.length > 0 && (
            <div className="space-y-2">
              {guidelines.map((g) => (
                <div key={g.guideline_id} className="flex flex-col justify-between gap-2 rounded-lg border border-emerald-500/35 bg-emerald-950/25 p-3 sm:flex-row sm:items-center">
                  <div className="flex items-start gap-2 text-xs">
                    <BookOpenCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                    <div>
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
                      Insert
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}

          {centerMode === "structured" ? (
            <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
              {activeTemplate.fields.map((def) => {
                const st = fields[def.field_id];
                const isEditing = editingFieldId === def.field_id;
                const isFullSpan = def.field_id === "impression" || def.field_id === "liver" || def.field_id === "kidneys";
                return (
                  <div
                    key={def.field_id}
                    onMouseEnter={() => setHighlightedUtteranceIds(st?.source_utterance_ids ?? [])}
                    onMouseLeave={() => setHighlightedUtteranceIds([])}
                    className={`rounded-lg border p-3 transition ${
                      isFullSpan ? "md:col-span-2" : ""
                    } ${
                      st?.is_abnormal
                        ? "border-sky-500/50 bg-sky-950/20"
                        : "border-slate-800/90 bg-slate-950/60 hover:border-slate-700"
                    }`}
                  >
                    <div className="mb-1 flex items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5 text-xs">
                        <span className="font-bold tracking-wide text-white">{def.label}</span>
                        {st?.is_abnormal && (
                          <span className="rounded bg-sky-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-sky-300">
                            Updated
                          </span>
                        )}
                        {st?.provenance_badge && (
                          <span className="rounded border border-cyan-500/40 bg-cyan-500/10 px-1.5 py-0.5 text-[10px] font-semibold text-cyan-300">
                            {st.provenance_badge}
                          </span>
                        )}
                        {st?.measurements && st.measurements.length > 0 && (
                          <span className="font-mono text-[11px] text-amber-400">
                            {st.measurements.map((m) => `${m.value} ${m.unit}`).join(", ")}
                          </span>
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
                      <div className="space-y-1.5">
                        <textarea
                          value={editingDraft}
                          onChange={(e) => setEditingDraft(e.target.value)}
                          rows={2}
                          className="w-full rounded border border-sky-500 bg-slate-950 p-2 text-xs text-slate-100"
                        />
                        <div className="flex justify-end gap-1.5">
                          <button type="button" onClick={() => setEditingFieldId(null)} className="rounded border border-slate-700 px-2 py-0.5 text-[11px] text-slate-300">
                            Cancel
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              wsRef.current?.updateFieldManual(def.field_id, editingDraft);
                              setEditingFieldId(null);
                            }}
                            className="rounded bg-sky-600 px-2.5 py-0.5 text-[11px] font-semibold text-white"
                          >
                            Save
                          </button>
                        </div>
                      </div>
                    ) : (
                      <p className={`text-[13px] leading-relaxed ${st?.is_abnormal ? "font-medium text-white" : "text-slate-400"}`}>
                        {st?.text ?? def.default_normal}
                      </p>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="min-h-[540px] rounded-lg border border-slate-800 bg-slate-950 p-4 text-sm leading-relaxed text-slate-100">
              <EditorContent editor={editor} />
            </div>
          )}
        </main>

        {/* RIGHT (5 cols): Full-Height Deterministic RIS / PACS Final Report Preview + Compact Parity Gate */}
        <aside className="sticky top-16 space-y-3 lg:col-span-5">
          <section className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-2.5">
              <div>
                <h2 className="text-sm font-bold text-white">Active Final Report (RIS / PACS)</h2>
                <p className="text-[11px] text-slate-400">Click any line to inspect spoken provenance</p>
              </div>
              <button
                type="button"
                onClick={() => void handleCopyReport()}
                className="inline-flex h-8 items-center gap-1.5 rounded-full bg-sky-600 px-3.5 text-xs font-semibold text-white hover:bg-sky-500"
              >
                {copiedReport ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                {copiedReport ? "Copied" : "Copy Report"}
              </button>
            </div>

            <div className="max-h-[64vh] min-h-[420px] space-y-1 overflow-y-auto rounded-lg border border-slate-800 bg-slate-950 p-4 font-mono text-xs leading-relaxed">
              {renderedLines.map((line) => (
                <button
                  key={line.line_id}
                  type="button"
                  onClick={() => {
                    setHighlightedUtteranceIds(line.source_utterance_ids);
                    if (line.source_utterance_ids.length > 0) setOpenDrawer("log");
                  }}
                  className={`block w-full whitespace-pre-wrap rounded px-1 -mx-1 text-left transition ${
                    line.is_header
                      ? "pt-1 font-bold text-white"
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

          {/* Compact Pre-Sign Parity Gate + Telemetry Line */}
          <section className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3">
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-white">
                {parityIssues.length === 0 ? (
                  <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
                ) : (
                  <AlertCircle className="h-3.5 w-3.5 text-amber-400" />
                )}
                Pre-Sign Parity Gate
              </span>
              <div className="flex items-center gap-3 font-mono text-[11px]">
                {lastMetrics && (
                  <span className="text-slate-500">
                    {lastMetrics.total_e2e_ms}ms · {lastMetrics.model_used}
                  </span>
                )}
                <span className={parityIssues.length === 0 ? "text-emerald-400" : "text-amber-400"}>
                  {parityIssues.length === 0 ? "Ready" : `${parityIssues.length} open`}
                </span>
              </div>
            </div>

            {parityIssues.length === 0 ? (
              <p className="flex items-center gap-1.5 text-xs text-slate-400">
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                Findings, Impression, and demographics ({patientContext.patient_sex}) aligned.
              </p>
            ) : (
              <div className="space-y-1.5">
                {parityIssues.map((issue) => (
                  <div
                    key={issue.issue_id}
                    className={`flex items-center justify-between gap-2 rounded border px-2.5 py-1.5 text-xs ${
                      issue.severity === "critical"
                        ? "border-rose-500/45 bg-rose-950/30 text-rose-200"
                        : "border-amber-500/45 bg-amber-950/25 text-amber-200"
                    }`}
                  >
                    <span>{issue.message}</span>
                    {issue.code === "FINDING_MISSING_FROM_IMPRESSION" && (
                      <button type="button" onClick={handleDraftImpression} className="shrink-0 text-[11px] font-semibold underline">
                        Draft Imp
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </aside>
      </div>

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
