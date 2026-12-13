"""Environment settings for Cloud Orchestrator."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    env: str = field(default_factory=lambda: os.getenv("RADSCRIBE_ENV", "local"))
    gcp_project_id: str = field(default_factory=lambda: os.getenv("GCP_PROJECT_ID", "radscribe-demo-project"))
    gcp_region: str = field(default_factory=lambda: os.getenv("GCP_REGION", "us-central1"))
    use_firestore_emulator: bool = field(
        default_factory=lambda: os.getenv("USE_FIRESTORE_EMULATOR", "true").lower() == "true"
    )
    use_in_memory_store: bool = field(
        default_factory=lambda: os.getenv("USE_IN_MEMORY_STORE", "true").lower() == "true"
    )
    auth_dev_bypass: bool = field(
        default_factory=lambda: os.getenv("AUTH_DEV_BYPASS", "true").lower() == "true"
    )
    use_mock_ai_adapters: bool = field(
        default_factory=lambda: os.getenv("USE_MOCK_AI_ADAPTERS", "true").lower() == "true"
    )
    vertex_ai_model: str = field(default_factory=lambda: os.getenv("VERTEX_AI_MODEL", "gemini-2.5-flash"))
    vertex_fallback_model: str = field(
        default_factory=lambda: os.getenv("VERTEX_FALLBACK_MODEL", "gemini-2.5-flash-lite")
    )
    enable_cloud_dlp: bool = field(
        default_factory=lambda: os.getenv("ENABLE_CLOUD_DLP", "false").lower() == "true"
    )
    stt_v2_location: str = field(default_factory=lambda: os.getenv("STT_V2_LOCATION", "us-central1"))
    stt_v2_model: str = field(default_factory=lambda: os.getenv("STT_V2_MODEL", "chirp_2"))
    device_token_secret: str = field(
        default_factory=lambda: os.getenv("DEVICE_TOKEN_SECRET", "local-dev-only-change-in-secret-manager")
    )
    cors_origins: list[str] = field(
        default_factory=lambda: [
            o.strip()
            for o in os.getenv("ORCHESTRATOR_CORS_ORIGINS", "http://localhost:3000,http://localhost:3002").split(",")
            if o.strip()
        ]
    )


def get_settings() -> Settings:
    return Settings()
