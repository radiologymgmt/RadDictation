"""CLI entrypoint for RadScribe Workstation Capture Agent (live, --replay demo, --calibrate)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path

from .calibration.profile import load_calibration_profile
from .ocr.pipeline import MarkingCapturePipeline
from .transport.streamer import DualPathStreamer


async def _run_replay_server(profile_path: Path, session_id: str, workstation_id: str) -> None:
    profile = load_calibration_profile(profile_path)
    streamer = DualPathStreamer(
        ws_host=os.getenv("AGENT_WS_HOST", "127.0.0.1"),
        ws_port=int(os.getenv("AGENT_WS_PORT", "8765")),
        orchestrator_url=os.getenv("AGENT_ORCHESTRATOR_URL", "http://localhost:8000"),
        device_token=os.getenv("AGENT_DEVICE_TOKEN"),
    )
    server = await streamer.start_server()
    print(f"RadScribe Agent loopback WebSocket listening on ws://127.0.0.1:{os.getenv('AGENT_WS_PORT', '8765')}")
    print(f"Loaded normalized profile '{profile.profile_id}' ({profile.layout_mode.value}) for session={session_id}")
    _ = MarkingCapturePipeline(profile=profile)
    try:
        await asyncio.Future()
    finally:
        server.close()
        await server.wait_closed()


def main() -> None:
    parser = argparse.ArgumentParser(description="RadScribe Zero-PHI Workstation Capture Agent")
    parser.add_argument(
        "--profile",
        type=Path,
        default=Path(os.getenv("AGENT_CALIBRATION_PROFILE", "seeds/calibration_mock_pacs_2x2.json")),
    )
    parser.add_argument("--session-id", default="demo_session_01")
    parser.add_argument("--workstation-id", default="ws_local_01")
    parser.add_argument("--replay", action="store_true", help="Run loopback WebSocket server in replay/demo mode")
    parser.add_argument("--calibrate", action="store_true", help="Print normalized calibration summary and exit")
    args = parser.parse_args()

    if args.calibrate:
        prof = load_calibration_profile(args.profile)
        print(json.dumps(prof.model_dump(mode="json"), indent=2))
        return

    asyncio.run(_run_replay_server(args.profile, args.session_id, args.workstation_id))


if __name__ == "__main__":
    main()
