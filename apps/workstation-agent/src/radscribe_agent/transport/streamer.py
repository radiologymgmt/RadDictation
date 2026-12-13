"""Dual-path transport: <150ms local loopback WebSocket server + async cloud HTTPS mirror.

Supports live radiologist monitor selection (Monitor 1, Monitor 2, or Both Monitors)
over the loopback control channel without restarting the workstation agent.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Callable, Optional

import httpx
import websockets
from radscribe_schemas import MarkingEvent, MonitorInfo, MonitorSelectionMode

from ..capture.screen import resolve_active_monitor_ids

logger = logging.getLogger("radscribe.transport")


class DualPathStreamer:
    """Broadcasts structured JSON MarkingEvents locally (ws://127.0.0.1) and mirrors asynchronously to Cloud Run."""

    def __init__(
        self,
        *,
        ws_host: str = "127.0.0.1",
        ws_port: int = 8765,
        orchestrator_url: Optional[str] = None,
        device_token: Optional[str] = None,
        monitors: Optional[list[MonitorInfo]] = None,
        selection_mode: MonitorSelectionMode = MonitorSelectionMode.BOTH,
        on_monitor_change: Optional[Callable[[MonitorSelectionMode, list[str]], None]] = None,
    ) -> None:
        self._ws_host = ws_host
        self._ws_port = ws_port
        self._orchestrator_url = orchestrator_url.rstrip("/") if orchestrator_url else None
        self._device_token = device_token
        self._clients: set[Any] = set()
        self._monitors: list[MonitorInfo] = monitors or [
            MonitorInfo(monitor_id="monitor_1", os_index=1, label="Monitor 1 — Left Diagnostic (Primary)", is_primary=True),
            MonitorInfo(monitor_id="monitor_2", os_index=2, label="Monitor 2 — Right Diagnostic (Comparison)", left=1920, is_primary=False),
        ]
        self._selection_mode = selection_mode
        self._active_monitors = resolve_active_monitor_ids(self._monitors, selection_mode)
        self._on_monitor_change = on_monitor_change

    @property
    def selection_mode(self) -> MonitorSelectionMode:
        return self._selection_mode

    @property
    def active_monitors(self) -> list[str]:
        return list(self._active_monitors)

    def _monitor_state_payload(self, event_type: str = "agent.monitors_updated") -> str:
        return json.dumps(
            {
                "type": event_type,
                "status": "connected",
                "zero_phi": True,
                "selection_mode": self._selection_mode.value,
                "active_monitors": self._active_monitors,
                "monitors": [m.model_dump(mode="json") for m in self._monitors],
            }
        )

    def set_monitor_selection(
        self,
        selection_mode: MonitorSelectionMode,
        explicit_monitor_ids: Optional[list[str]] = None,
    ) -> list[str]:
        self._selection_mode = selection_mode
        available_ids = {m.monitor_id for m in self._monitors}
        if explicit_monitor_ids:
            filtered = [mid for mid in explicit_monitor_ids if mid in available_ids]
            self._active_monitors = filtered or resolve_active_monitor_ids(self._monitors, selection_mode)
        else:
            self._active_monitors = resolve_active_monitor_ids(self._monitors, selection_mode)
        if self._on_monitor_change:
            self._on_monitor_change(self._selection_mode, list(self._active_monitors))
        return list(self._active_monitors)

    async def _ws_handler(self, websocket: Any) -> None:
        self._clients.add(websocket)
        try:
            await websocket.send(self._monitor_state_payload("agent.hello"))
            async for raw_msg in websocket:
                try:
                    msg = json.loads(str(raw_msg))
                except Exception:
                    continue
                msg_type = msg.get("type")
                if msg_type == "agent.list_monitors":
                    await websocket.send(self._monitor_state_payload("agent.monitors_updated"))
                elif msg_type == "agent.set_monitors":
                    raw_mode = str(msg.get("selection_mode", "both"))
                    try:
                        mode = MonitorSelectionMode(raw_mode)
                    except ValueError:
                        mode = MonitorSelectionMode.BOTH
                    explicit = msg.get("active_monitors")
                    self.set_monitor_selection(
                        mode,
                        explicit if isinstance(explicit, list) else None,
                    )
                    await self._broadcast_raw(self._monitor_state_payload("agent.monitors_updated"))
        finally:
            self._clients.discard(websocket)

    async def _broadcast_raw(self, payload_json: str) -> None:
        if self._clients:
            await asyncio.gather(
                *(client.send(payload_json) for client in list(self._clients)),
                return_exceptions=True,
            )

    async def start_server(self) -> Any:
        return await websockets.serve(self._ws_handler, self._ws_host, self._ws_port)

    async def emit(self, event: MarkingEvent) -> None:
        # Respect active monitor selection filter when monitor_id is tagged
        if event.monitor_id and event.monitor_id not in self._active_monitors:
            return

        payload_json = event.model_dump_json()

        # 1. Local loopback WebSocket broadcast (<150ms path)
        await self._broadcast_raw(payload_json)

        # 2. Async HTTPS mirror to cloud-orchestrator (never blocks local capture)
        if self._orchestrator_url:
            asyncio.create_task(self._mirror_to_cloud(event))

    async def _mirror_to_cloud(self, event: MarkingEvent) -> None:
        headers = {"Content-Type": "application/json"}
        if self._device_token:
            headers["X-Device-Token"] = self._device_token
        url = f"{self._orchestrator_url}/api/v1/sessions/{event.session_id}/markings"
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(url, content=event.model_dump_json(), headers=headers)
        except Exception as exc:
            logger.warning("Async cloud mirror failed (local loopback unaffected): %s", exc)
