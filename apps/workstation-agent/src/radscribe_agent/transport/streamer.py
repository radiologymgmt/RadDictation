"""Dual-path transport: <150ms local loopback WebSocket server + async cloud HTTPS mirror."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Optional

import httpx
import websockets
from radscribe_schemas import MarkingEvent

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
    ) -> None:
        self._ws_host = ws_host
        self._ws_port = ws_port
        self._orchestrator_url = orchestrator_url.rstrip("/") if orchestrator_url else None
        self._device_token = device_token
        self._clients: set[Any] = set()

    async def _ws_handler(self, websocket: Any) -> None:
        self._clients.add(websocket)
        try:
            await websocket.send(json.dumps({"type": "agent.hello", "status": "connected", "zero_phi": True}))
            async for _ in websocket:
                pass
        finally:
            self._clients.discard(websocket)

    async def start_server(self) -> Any:
        return await websockets.serve(self._ws_handler, self._ws_host, self._ws_port)

    async def emit(self, event: MarkingEvent) -> None:
        payload_json = event.model_dump_json()

        # 1. Local loopback WebSocket broadcast (<150ms path)
        if self._clients:
            await asyncio.gather(
                *(client.send(payload_json) for client in list(self._clients)),
                return_exceptions=True,
            )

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
