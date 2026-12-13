/**
 * Local Loopback WebSocket Client (<150ms real-time path from workstation-agent).
 * Automatically reconnects, tracks delivery latency, and controls dual-monitor capture
 * (Monitor 1, Monitor 2, or Both Monitors) live without restarting the local agent.
 */

import type { MarkingEventDto } from "../api";

export type LoopbackConnectionState = "connected" | "connecting" | "offline";
export type MonitorSelectionMode = "monitor_1" | "monitor_2" | "both";

export interface AgentMonitorInfo {
  monitor_id: string;
  os_index: number;
  label: string;
  left: number;
  top: number;
  width: number;
  height: number;
  dpi_scale: number;
  is_primary: boolean;
}

export interface AgentMonitorState {
  selectionMode: MonitorSelectionMode;
  activeMonitors: string[];
  monitors: AgentMonitorInfo[];
}

export class LoopbackAgentClient {
  private ws: WebSocket | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private closedManually = false;
  private hasConnectedOnce = false;

  constructor(
    private readonly url: string,
    private readonly onMarking: (ev: MarkingEventDto, deliveryMs: number) => void,
    private readonly onStateChange: (state: LoopbackConnectionState) => void,
    private readonly onMonitorStateChange?: (state: AgentMonitorState) => void
  ) {}

  connect(): void {
    this.closedManually = false;
    this.onStateChange("connecting");
    try {
      const ws = new WebSocket(this.url);
      this.ws = ws;
      ws.onopen = () => {
        this.hasConnectedOnce = true;
        this.onStateChange("connected");
        this.requestMonitors();
      };
      ws.onmessage = (msg) => {
        try {
          const parsed = JSON.parse(String(msg.data));
          if (parsed?.type === "agent.hello" || parsed?.type === "agent.monitors_updated") {
            if (Array.isArray(parsed.monitors) && this.onMonitorStateChange) {
              this.onMonitorStateChange({
                selectionMode: (parsed.selection_mode || "both") as MonitorSelectionMode,
                activeMonitors: Array.isArray(parsed.active_monitors) ? parsed.active_monitors : ["monitor_1", "monitor_2"],
                monitors: parsed.monitors as AgentMonitorInfo[],
              });
            }
            return;
          }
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
        // Only auto-reconnect if a local desktop agent was actually running in this session
        if (!this.closedManually && this.hasConnectedOnce) {
          this.reconnectTimer = setTimeout(() => this.connect(), 5000);
        }
      };
      ws.onerror = () => {
        this.onStateChange("offline");
      };
    } catch {
      this.onStateChange("offline");
    }
  }

  requestMonitors(): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: "agent.list_monitors" }));
    }
  }

  setMonitorSelection(selectionMode: MonitorSelectionMode, activeMonitors?: string[]): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(
        JSON.stringify({
          type: "agent.set_monitors",
          selection_mode: selectionMode,
          ...(activeMonitors ? { active_monitors: activeMonitors } : {}),
        })
      );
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
