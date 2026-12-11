"""Pluggable TranscriptionProvider for Google Cloud Speech-to-Text V2 (gated by AI kill-switch)."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, Protocol

from radscribe_schemas import UsageTelemetryEvent

from ..config.ai_guard import RuntimeFlagsGuard
from ..store import StateStore

CT_CAP_PHRASE_HINTS = [
    "millimeters",
    "centimeters",
    "Hounsfield units",
    "pulmonary nodule",
    "right upper lobe",
    "left lower lobe",
    "subcarinal lymph node",
    "mediastinal",
    "hepatic cyst",
    "segment VII",
    "hydronephrosis",
    "Insert normal CT CAP",
    "Insert measurement",
    "Insert all",
]


@dataclass(frozen=True)
class TranscriptionResult:
    mode: str
    reason: str
    transcript: str
    provider: str
    audio_duration_sec: float


class TranscriptionProvider(Protocol):
    def transcribe(
        self,
        audio_bytes: bytes,
        sample_rate_hz: int,
        phrase_hints: list[str],
    ) -> tuple[str, float]:
        """Return (transcript_text, duration_seconds)."""
        ...


class MockSTTProvider:
    """Local/CI deterministic speech adapter (never makes network calls)."""

    def __init__(self) -> None:
        self.call_count = 0

    def transcribe(
        self,
        audio_bytes: bytes,
        sample_rate_hz: int,
        phrase_hints: list[str],
    ) -> tuple[str, float]:
        self.call_count += 1
        # If test sends UTF-8 demo text encoded as audio_bytes, echo it cleanly
        try:
            decoded = audio_bytes.decode("utf-8").strip()
            if decoded and decoded.isprintable():
                return decoded, 3.2
        except UnicodeDecodeError:
            pass
        return "Right upper lobe pulmonary nodule measures 18.4 millimeters.", 3.5


class CloudSTTV2Provider:
    """Google Cloud Speech-to-Text V2 adapter with regional endpoint pinning & PhraseSet."""

    def __init__(self, project_id: str, location: str = "us-central1", model: str = "chirp_2") -> None:
        self._project_id = project_id
        self._location = location
        self._model = model

    def transcribe(
        self,
        audio_bytes: bytes,
        sample_rate_hz: int,
        phrase_hints: list[str],
    ) -> tuple[str, float]:
        from google.api_core.client_options import ClientOptions  # type: ignore
        from google.cloud.speech_v2 import SpeechClient  # type: ignore
        from google.cloud.speech_v2.types import cloud_speech  # type: ignore

        endpoint = f"{self._location}-speech.googleapis.com" if self._location != "global" else "speech.googleapis.com"
        client = SpeechClient(client_options=ClientOptions(api_endpoint=endpoint))
        recognizer = f"projects/{self._project_id}/locations/{self._location}/recognizers/_"

        adaptation = cloud_speech.SpeechAdaptation(
            phrase_sets=[
                cloud_speech.SpeechAdaptation.AdaptationPhraseSet(
                    inline_phrase_set=cloud_speech.PhraseSet(
                        phrases=[cloud_speech.PhraseSet.Phrase(value=p, boost=10.0) for p in phrase_hints]
                    )
                )
            ]
        )
        config = cloud_speech.RecognitionConfig(
            auto_decoding_config=cloud_speech.AutoDetectDecodingConfig(),
            language_codes=["en-US"],
            model=self._model,
            adaptation=adaptation,
            features=cloud_speech.RecognitionFeatures(enable_automatic_punctuation=True),
        )
        request = cloud_speech.RecognizeRequest(recognizer=recognizer, config=config, content=audio_bytes)
        response = client.recognize(request=request)
        text = " ".join(r.alternatives[0].transcript for r in response.results if r.alternatives).strip()
        duration_sec = max(1.0, len(audio_bytes) / max(1, sample_rate_hz * 2))
        return text, round(duration_sec, 2)


def transcribe_audio_gated(
    *,
    audio_b64: str,
    sample_rate_hz: int,
    guard: RuntimeFlagsGuard,
    store: StateStore,
    provider: TranscriptionProvider,
    model_name: str = "chirp_2",
    session_id: Optional[str] = None,
    provider_label: str = "mock_stt",
) -> TranscriptionResult:
    """Strictly fail-closed STT gate: zero outbound calls when AI is OFF or expired."""
    decision = guard.evaluate()
    if not decision.allowed:
        return TranscriptionResult(
            mode="keyboard_fallback_zero_cost",
            reason=decision.reason,
            transcript="",
            provider="keyboard_fallback",
            audio_duration_sec=0.0,
        )

    audio_bytes = base64.b64decode(audio_b64)
    text, duration_sec = provider.transcribe(audio_bytes, sample_rate_hz, CT_CAP_PHRASE_HINTS)

    # Approximate Cloud STT V2 spend telemetry (~$0.016/min)
    est_cost = round((duration_sec / 60.0) * 0.016, 6)
    store.record_usage(
        UsageTelemetryEvent(
            session_id=session_id,
            provider="cloud_stt_v2",
            model_name=model_name,
            audio_seconds=duration_sec,
            estimated_cost_usd=est_cost,
            recorded_at=datetime.now(timezone.utc),
        )
    )
    return TranscriptionResult(
        mode="cloud_stt_v2_live",
        reason=decision.reason,
        transcript=text,
        provider=provider_label,
        audio_duration_sec=duration_sec,
    )
