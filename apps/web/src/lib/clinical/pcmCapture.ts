/**
 * 16kHz Mono Int16 PCM audio capture with 2-frame pre-roll buffer, adaptive noise-floor VAD,
 * configurable silence hangover, and live browser/iframe microphone diagnostics.
 */

export type VadSensitivity = "fast" | "balanced" | "deliberate";

export const VAD_THRESHOLDS_MS: Record<VadSensitivity, number> = {
  fast: 400,
  balanced: 550,
  deliberate: 750,
};

export interface MicDiagnostic {
  state: "ready" | "granted" | "prompt" | "denied" | "iframe_blocked" | "insecure_origin" | "no_device" | "error";
  title: string;
  reason: string;
  remedy: string;
  isEmbeddedIframe: boolean;
  permissionState: string;
  featurePolicyAllowed: boolean | null;
  audioInputCount: number | null;
}

export async function diagnoseMicrophoneAccess(): Promise<MicDiagnostic> {
  if (typeof window === "undefined") {
    return {
      state: "prompt",
      title: "Microphone ready in browser",
      reason: "Server render context.",
      remedy: "Click Start Dictation (F9) in browser.",
      isEmbeddedIframe: false,
      permissionState: "unknown",
      featurePolicyAllowed: null,
      audioInputCount: null,
    };
  }

  const isEmbeddedIframe = window.self !== window.top;
  let featurePolicyAllowed: boolean | null = null;
  try {
    const fp = (document as unknown as { featurePolicy?: { allowsFeature?: (f: string) => boolean } }).featurePolicy;
    if (fp?.allowsFeature) featurePolicyAllowed = fp.allowsFeature("microphone");
  } catch {
    featurePolicyAllowed = null;
  }

  if (!window.isSecureContext) {
    return {
      state: "insecure_origin",
      title: "HTTPS Required for Microphone",
      reason: "Browser blocks getUserMedia on non-HTTPS origins (except localhost).",
      remedy: "Open RadScribe over HTTPS or http://localhost:3000.",
      isEmbeddedIframe,
      permissionState: "blocked",
      featurePolicyAllowed,
      audioInputCount: null,
    };
  }

  if (featurePolicyAllowed === false) {
    return {
      state: "iframe_blocked",
      title: "Embedded Frame Blocks Microphone",
      reason: "Parent iframe Permissions-Policy disallows microphone access.",
      remedy: "Open RadScribe in a standalone browser tab.",
      isEmbeddedIframe,
      permissionState: "denied",
      featurePolicyAllowed,
      audioInputCount: null,
    };
  }

  let permissionState = "unknown";
  try {
    if (navigator.permissions?.query) {
      const res = await navigator.permissions.query({ name: "microphone" as PermissionName });
      permissionState = res.state;
    }
  } catch {
    permissionState = "unknown";
  }

  let audioInputCount: number | null = null;
  try {
    if (navigator.mediaDevices?.enumerateDevices) {
      const devices = await navigator.mediaDevices.enumerateDevices();
      audioInputCount = devices.filter((d) => d.kind === "audioinput").length;
    }
  } catch {
    audioInputCount = null;
  }

  if (permissionState === "denied") {
    return {
      state: "denied",
      title: "Microphone Permission Denied",
      reason: "Browser site settings currently block microphone access for this origin.",
      remedy: "Click the lock icon in the browser address bar, allow Microphone, and click Re-check.",
      isEmbeddedIframe,
      permissionState,
      featurePolicyAllowed,
      audioInputCount,
    };
  }

  if (audioInputCount === 0) {
    return {
      state: "no_device",
      title: "No Microphone Detected",
      reason: "No audio input device was reported by the OS/browser.",
      remedy: "Connect a USB dictation mic (e.g., SpeechMike/PowerMic) or enable your system microphone.",
      isEmbeddedIframe,
      permissionState,
      featurePolicyAllowed,
      audioInputCount,
    };
  }

  return {
    state: permissionState === "granted" ? "granted" : "prompt",
    title: "Microphone Ready",
    reason: "Browser and OS audio input available.",
    remedy: "Press F9 or click Start Dictation to stream 16kHz PCM audio.",
    isEmbeddedIframe,
    permissionState,
    featurePolicyAllowed,
    audioInputCount,
  };
}

export interface PcmCaptureCallbacks {
  onAudioLevel: (rms: number, speechActive: boolean) => void;
  onPcmFrame: (pcm16: Int16Array, seq: number) => void;
  onUtteranceCommit: (vadMs: number) => void;
  onError: (msg: string, diagnostic?: MicDiagnostic) => void;
}

export class ClinicalPcmCapture {
  private stream: MediaStream | null = null;
  private audioCtx: AudioContext | null = null;
  private processor: ScriptProcessorNode | null = null;
  private sensitivity: VadSensitivity = "balanced";
  private seq = 0;
  private noiseFloor = 0.008;
  private speechActive = false;
  private hasSpokenSinceCommit = false;
  private silenceStartMs: number | null = null;
  private preRoll: Int16Array[] = [];

  constructor(private readonly cb: PcmCaptureCallbacks) {}

  setSensitivity(s: VadSensitivity): void {
    this.sensitivity = s;
  }

  private downsampleTo16k(input: Float32Array, inputSampleRate: number): Int16Array {
    if (inputSampleRate === 16000) {
      const out = new Int16Array(input.length);
      for (let i = 0; i < input.length; i++) {
        const s = Math.max(-1, Math.min(1, input[i]));
        out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
      }
      return out;
    }
    const ratio = inputSampleRate / 16000;
    const newLen = Math.max(1, Math.round(input.length / ratio));
    const out = new Int16Array(newLen);
    for (let i = 0; i < newLen; i++) {
      const idx = Math.min(input.length - 1, Math.floor(i * ratio));
      const s = Math.max(-1, Math.min(1, input[idx]));
      out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    return out;
  }

  async start(): Promise<boolean> {
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      this.audioCtx = new Ctx();
      const source = this.audioCtx.createMediaStreamSource(this.stream);
      const processor = this.audioCtx.createScriptProcessor(2048, 1, 1);
      this.processor = processor;
      this.seq = 0;
      this.preRoll = [];
      this.speechActive = false;
      this.hasSpokenSinceCommit = false;
      this.silenceStartMs = null;

      processor.onaudioprocess = (ev) => {
        const samples = ev.inputBuffer.getChannelData(0);
        let sumSq = 0;
        for (let i = 0; i < samples.length; i++) sumSq += samples[i] * samples[i];
        const rms = Math.sqrt(sumSq / samples.length);

        const threshold = Math.max(0.014, this.noiseFloor * 2.4);
        const now = performance.now();
        const pcm16 = this.downsampleTo16k(samples, this.audioCtx?.sampleRate || 16000);

        if (rms >= threshold) {
          if (!this.speechActive) {
            for (const buffered of this.preRoll) {
              this.cb.onPcmFrame(buffered, ++this.seq);
            }
            this.preRoll = [];
          }
          this.speechActive = true;
          this.hasSpokenSinceCommit = true;
          this.silenceStartMs = null;
          this.cb.onPcmFrame(pcm16, ++this.seq);
        } else {
          this.noiseFloor = this.noiseFloor * 0.96 + rms * 0.04;
          if (this.speechActive) {
            this.cb.onPcmFrame(pcm16, ++this.seq);
            if (this.silenceStartMs === null) {
              this.silenceStartMs = now;
            } else if (now - this.silenceStartMs >= VAD_THRESHOLDS_MS[this.sensitivity]) {
              const vadMs = Math.round(now - this.silenceStartMs);
              this.speechActive = false;
              this.hasSpokenSinceCommit = false;
              this.silenceStartMs = null;
              this.cb.onUtteranceCommit(vadMs);
            }
          } else {
            this.preRoll.push(pcm16);
            if (this.preRoll.length > 2) this.preRoll.shift();
          }
        }
        this.cb.onAudioLevel(rms, this.speechActive);
      };

      source.connect(processor);
      processor.connect(this.audioCtx.destination);
      return true;
    } catch (err) {
      const diag = await diagnoseMicrophoneAccess();
      this.cb.onError(err instanceof Error ? err.message : "Unable to start microphone", diag);
      this.stop();
      return false;
    }
  }

  forceCommit(): void {
    if (this.hasSpokenSinceCommit || this.speechActive) {
      this.speechActive = false;
      this.hasSpokenSinceCommit = false;
      this.silenceStartMs = null;
      this.cb.onUtteranceCommit(0);
    }
  }

  stop(): void {
    if (this.processor) {
      this.processor.disconnect();
      this.processor.onaudioprocess = null;
      this.processor = null;
    }
    if (this.audioCtx) {
      void this.audioCtx.close();
      this.audioCtx = null;
    }
    if (this.stream) {
      for (const track of this.stream.getTracks()) track.stop();
      this.stream = null;
    }
    this.speechActive = false;
    this.hasSpokenSinceCommit = false;
  }
}
