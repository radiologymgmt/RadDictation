/**
 * Continuous zero-cost browser Web Speech API controller (Chrome/Edge).
 * Enables instant hands-free dictation even in $0.00 AI Standby Mode so spoken findings
 * automatically populate and override the matching structured template fields in real time.
 */

interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: {
    length: number;
    [index: number]: {
      isFinal: boolean;
      [index: number]: { transcript: string };
    };
  };
}

interface SpeechRecognitionLike {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((ev: SpeechRecognitionEventLike) => void) | null;
  onerror: ((ev: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

type SpeechCtor = new () => SpeechRecognitionLike;

export interface BrowserSpeechCallbacks {
  onInterim: (text: string) => void;
  onFinal: (text: string) => void;
  onStateChange: (active: boolean) => void;
  onError: (msg: string) => void;
}

export class BrowserSpeechController {
  private rec: SpeechRecognitionLike | null = null;
  private shouldRun = false;

  constructor(private readonly cb: BrowserSpeechCallbacks) {}

  static isSupported(): boolean {
    if (typeof window === "undefined") return false;
    const w = window as unknown as { SpeechRecognition?: SpeechCtor; webkitSpeechRecognition?: SpeechCtor };
    return Boolean(w.SpeechRecognition || w.webkitSpeechRecognition);
  }

  start(): boolean {
    if (typeof window === "undefined") return false;
    const w = window as unknown as { SpeechRecognition?: SpeechCtor; webkitSpeechRecognition?: SpeechCtor };
    const Ctor = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!Ctor) return false;

    this.shouldRun = true;
    try {
      const rec = new Ctor();
      rec.continuous = true;
      rec.interimResults = true;
      rec.lang = "en-US";

      rec.onresult = (ev) => {
        let interim = "";
        for (let i = ev.resultIndex; i < ev.results.length; i++) {
          const res = ev.results[i];
          const text = (res[0]?.transcript || "").trim();
          if (!text) continue;
          if (res.isFinal) {
            this.cb.onInterim("");
            this.cb.onFinal(text);
          } else {
            interim += (interim ? " " : "") + text;
          }
        }
        if (interim) this.cb.onInterim(interim);
      };

      rec.onerror = (ev) => {
        if (ev.error === "no-speech" || ev.error === "aborted") return;
        if (ev.error === "not-allowed" || ev.error === "service-not-allowed") {
          this.shouldRun = false;
          this.cb.onStateChange(false);
          this.cb.onError("Microphone permission blocked by browser. Allow microphone access and retry.");
        }
      };

      rec.onend = () => {
        if (this.shouldRun) {
          try {
            rec.start();
          } catch {
            this.shouldRun = false;
            this.cb.onStateChange(false);
          }
        } else {
          this.cb.onStateChange(false);
        }
      };

      this.rec = rec;
      rec.start();
      this.cb.onStateChange(true);
      return true;
    } catch (err) {
      this.shouldRun = false;
      this.cb.onStateChange(false);
      this.cb.onError(err instanceof Error ? err.message : "Could not start browser speech recognition");
      return false;
    }
  }

  stop(): void {
    this.shouldRun = false;
    this.cb.onInterim("");
    if (this.rec) {
      try {
        this.rec.stop();
      } catch {
        // ignore
      }
      this.rec = null;
    }
    this.cb.onStateChange(false);
  }
}
