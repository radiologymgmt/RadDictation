"""20-concurrent-radiologist WebSocket latency benchmark targeting <2.0s P95 on /ws/dictation."""

from __future__ import annotations

import asyncio
import json
import os
import statistics
import time

import websockets

TARGET_WS = os.getenv("RADSCRIBE_WS_URL", "ws://localhost:8000/ws/dictation")
UTTERANCES = [
    "Right upper lobe 8 mm solid pulmonary nodule.",
    "No pneumothorax or pleural effusion.",
    "Impression: 8 mm right upper lobe pulmonary nodule.",
]


async def simulate_radiologist(user_idx: int) -> list[float]:
    latencies: list[float] = []
    async with websockets.connect(TARGET_WS) as ws:
        await ws.send(
            json.dumps(
                {
                    "type": "init_session",
                    "sessionId": f"load_user_{user_idx}",
                    "templateId": "ct_cap_default",
                }
            )
        )
        await ws.recv()

        for text in UTTERANCES:
            t0 = time.perf_counter()
            await ws.send(
                json.dumps(
                    {
                        "type": "utterance_text",
                        "text": text,
                        "source": "sample_case",
                    }
                )
            )
            await ws.recv()
            latencies.append((time.perf_counter() - t0) * 1000.0)
            await asyncio.sleep(0.2)
    return latencies


async def main() -> None:
    results = await asyncio.gather(*(simulate_radiologist(i) for i in range(20)))
    all_ms = sorted(ms for user_ms in results for ms in user_ms)
    p50 = statistics.median(all_ms)
    p95 = all_ms[max(0, int(len(all_ms) * 0.95) - 1)]
    print(f"20-User Concurrent Load Test ({TARGET_WS}) -> turns={len(all_ms)} p50={p50:.1f}ms p95={p95:.1f}ms")
    assert p95 < 2000.0, f"P95 {p95:.1f}ms exceeded 2000ms SLA"


if __name__ == "__main__":
    asyncio.run(main())
