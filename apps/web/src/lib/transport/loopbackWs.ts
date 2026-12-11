/**
 * Local Loopback WebSocket Client (<150ms real-time path from workstation-agent).
 * Automatically reconnects and tracks end-to-end delivery latency without cloud dependency.
 */

import type { MarkingEventDto } from "../api";

export type LoopbackConnectionState = "connected" | "connecting" | "offline";

export class LoopbackAgentClient {
  private ws: WebSocket | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private closedManually = false;

  constructor(
    private readonly url: string,
    private readonly onMarking: (ev: MarkingEventDto, deliveryMs: number) => void,
    private readonly onStateChange: (state: LoopbackConnectionState) => void
  ) {}

  connect(): void {
    this.closedManually = false;
    this.onStateChange("connecting");
    try {
      const ws = new WebSocket(this.url);
      this.ws = ws;
      ws.onopen = () => this.onStateChange("connected");
      ws.onmessage = (msg) => {
        try {
          const parsed = JSON.parse(String(msg.data));
          if (parsed?.event_type?.startsWith("marking.")) {
            const deliveryMs = Math.max(1, Date.now() - Number(parsed.client_ts_ms || Date.now()));
            this.onMarking(parsed as MarkingEventDto, deliveryMs);
          }
        } catch {
          // Ignore non-event heartbeat frames
        }
      };
      ws.onclose = () => {
        this.onStateChange("offline");
        if (!this.closedManually) {
          this.reconnectTimer = setTimeout(() => this.connect(), 3000);
        }
      };
      ws.onerror = () => {
        this.onStateChange("offline");
      };
    } catch {
      this.onStateChange("offline");
    }
  }

  disconnect(): void {
    this.closedManually = true;
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
    this.onStateChange("offline");
  }
}
