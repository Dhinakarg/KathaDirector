"""TTS client wrapper for Sarvam's latest TTS model.

Handles client initialization with timeout=90, <=500-char enforcement,
wall-clock latency tracking, request_id/warnings extraction, and base64
WAV decoding.
"""

from __future__ import annotations

import base64
import logging
import os
import time
import uuid
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

MAX_TTS_CHARS = 500
DEFAULT_TIMEOUT_SECONDS = 90

VOICES_BY_CATEGORY: dict[str, list[dict[str, str]]] = {
    "Horror & Suspense": [
        {"id": "mukul_hi_suspense", "label": "Mukul (Hindi Suspense)", "language_code": "hi-IN"},
        {"id": "rustom_en_suspense", "label": "Rustom (English Suspense)", "language_code": "en-IN"},
        {"id": "aravind_ta_suspense", "label": "Aravind (Tamil Suspense)", "language_code": "ta-IN"},
        {"id": "bimal_bn_suspense", "label": "Bimal (Bengali Suspense)", "language_code": "bn-IN"},
    ],
    "Romantic & Whisper": [
        {"id": "simran_hi_latenight", "label": "Simran (Hindi Late Night)", "language_code": "hi-IN"},
        {"id": "ratan_hi_latenight_warm", "label": "Ratan (Hindi Warm Late Night)", "language_code": "hi-IN"},
        {"id": "chandrika_en_stories", "label": "Chandrika (English Stories)", "language_code": "en-IN"},
        {"id": "neha_en_latenight", "label": "Neha (English Late Night)", "language_code": "en-IN"},
    ],
    "Narration & Regional": [
        {"id": "mrunal_mr_narration", "label": "Mrunal (Marathi Narration)", "language_code": "mr-IN"},
        {"id": "gokul_ta_narration", "label": "Gokul (Tamil Narration)", "language_code": "ta-IN"},
        {"id": "kavitha_te_narration", "label": "Kavitha (Telugu Narration)", "language_code": "te-IN"},
        {"id": "suchitra_kn_narration", "label": "Suchitra (Kannada Narration)", "language_code": "kn-IN"},
        {"id": "harpreet_pa_narration", "label": "Harpreet (Punjabi Narration)", "language_code": "pa-IN"},
        {"id": "roopa_bn_conversational", "label": "Roopa (Bengali Conversational)", "language_code": "bn-IN"},
        {"id": "pooja_gu_conversational", "label": "Pooja (Gujarati Conversational)", "language_code": "gu-IN"},
    ],
    "Companion": [
        {"id": "aparna_en_companion", "label": "Aparna (English Companion)", "language_code": "en-IN"},
        {"id": "roopa_hi_companion", "label": "Roopa (Hindi Companion)", "language_code": "hi-IN"},
        {"id": "shubh_enhi_companion", "label": "Shubh (En-Hi Companion)", "language_code": "hi-IN"},
    ],
}

ALL_VOICE_IDS: list[str] = [
    v["id"] for voices in VOICES_BY_CATEGORY.values() for v in voices
]

LANGUAGE_OPTIONS: dict[str, str] = {
    "Hindi (hi-IN)": "hi-IN",
    "Indian English (en-IN)": "en-IN",
    "Tamil (ta-IN)": "ta-IN",
    "Telugu (te-IN)": "te-IN",
    "Kannada (kn-IN)": "kn-IN",
    "Marathi (mr-IN)": "mr-IN",
    "Punjabi (pa-IN)": "pa-IN",
    "Bengali (bn-IN)": "bn-IN",
    "Gujarati (gu-IN)": "gu-IN",
    "Malayalam (ml-IN)": "ml-IN",
    "Odia (od-IN)": "od-IN",
}


def get_client(api_key: str | None = None, timeout: int = DEFAULT_TIMEOUT_SECONDS):
    """Initialize and return a SarvamAI client with the configured timeout."""
    from sarvamai import SarvamAI

    resolved_key = api_key or os.getenv("SARVAM_API_KEY")
    if not resolved_key:
        raise ValueError(
            "SARVAM_API_KEY is not set. Add it to your .env file or environment variables."
        )
    return SarvamAI(api_subscription_key=resolved_key, timeout=timeout)


def _extract_field(obj: Any, *names: str, default: Any = None) -> Any:
    """Safely extract a field from either a dict or an attribute-bearing object."""
    if obj is None:
        return default
    for name in names:
        if isinstance(obj, dict) and name in obj:
            return obj[name]
        if hasattr(obj, name):
            return getattr(obj, name)
    return default


def _extract_warnings(response: Any) -> list[str]:
    """Normalize any warnings field from the TTS response into a list of strings."""
    raw = _extract_field(response, "warnings", "warning", default=None)
    if raw is None:
        return []
    if isinstance(raw, list):
        return [str(item) for item in raw if item is not None]
    if isinstance(raw, (tuple, set)):
        return [str(item) for item in raw if item is not None]
    return [str(raw)]


def _extract_audio_base64(response: Any) -> str:
    """Extract base64-encoded audio from response.audios[0]."""
    audios = _extract_field(response, "audios", default=None)
    if not audios or not isinstance(audios, (list, tuple)):
        raise ValueError("TTS response did not contain an 'audios' list with audio data.")
    audio_item = audios[0]
    if isinstance(audio_item, bytes):
        return base64.b64encode(audio_item).decode("ascii")
    if isinstance(audio_item, str):
        # Strip optional data URI prefix if present
        if "," in audio_item and audio_item.startswith("data:"):
            return audio_item.split(",", 1)[1]
        return audio_item
    raise ValueError(f"Unsupported audio payload type: {type(audio_item).__name__}")


def _save_wav(audio_b64: str, out_path: str) -> str:
    """Decode base64 audio and persist it as a WAV file."""
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    audio_bytes = base64.b64decode(audio_b64)
    target.write_bytes(audio_bytes)
    return str(target)


def synthesize_clip(
    text: str,
    language_code: str,
    speaker: str,
    pace: float = 1.0,
    pitch: float = 0.0,
    loudness: float = 1.0,
    out_path: str | None = None,
) -> dict[str, Any]:
    """Synthesize a single expressive audio clip via Sarvam's latest TTS model.

    Returns a structured dictionary containing:
        ok, out_path, latency_ms, request_id, warnings, error, char_count
    """
    char_count = len(text or "")
    warnings: list[str] = []

    if out_path is None:
        tmp_dir = Path(__file__).resolve().parent / "tmp_audio"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        out_path = str(tmp_dir / f"clip_{uuid.uuid4().hex[:10]}.wav")

    if not text or not text.strip():
        return {
            "ok": False,
            "out_path": out_path,
            "latency_ms": 0,
            "request_id": None,
            "warnings": warnings,
            "error": "Input text is empty.",
            "char_count": char_count,
        }

    if char_count > MAX_TTS_CHARS:
        msg = (
            f"Input text exceeds {MAX_TTS_CHARS} characters "
            f"(got {char_count}). Shorten the line or split into chunks."
        )
        logger.warning(msg)
        warnings.append(msg)
        return {
            "ok": False,
            "out_path": out_path,
            "latency_ms": 0,
            "request_id": None,
            "warnings": warnings,
            "error": msg,
            "char_count": char_count,
        }

    start = time.perf_counter()
    request_id: str | None = None

    try:
        client = get_client(timeout=DEFAULT_TIMEOUT_SECONDS)
        response = client.text_to_speech.convert(
            text=text,
            language_code=language_code,
            speaker=speaker,
            model="bulbul:v4-pro",
            pace=pace,
            pitch=pitch,
            loudness=loudness,
        )
        latency_ms = int((time.perf_counter() - start) * 1000)

        request_id = _extract_field(response, "request_id", "requestId", default=None)
        if request_id is not None:
            request_id = str(request_id)
        warnings.extend(_extract_warnings(response))

        audio_b64 = _extract_audio_base64(response)
        saved_path = _save_wav(audio_b64, out_path)

        return {
            "ok": True,
            "out_path": saved_path,
            "latency_ms": latency_ms,
            "request_id": request_id,
            "warnings": warnings,
            "error": None,
            "char_count": char_count,
        }
    except Exception as exc:
        latency_ms = int((time.perf_counter() - start) * 1000)
        logger.exception("TTS synthesis failed: %s", exc)
        # Attempt to pull request_id off API exceptions when available
        exc_req_id = _extract_field(exc, "request_id", "requestId", default=None)
        if exc_req_id is not None and request_id is None:
            request_id = str(exc_req_id)
        return {
            "ok": False,
            "out_path": out_path,
            "latency_ms": latency_ms,
            "request_id": request_id,
            "warnings": warnings,
            "error": f"{type(exc).__name__}: {exc}",
            "char_count": char_count,
        }


def stitch_clips(wav_paths: list[str], out_path: str, pause_ms: int = 350) -> str | None:
    """Stitch multiple WAV clips into a single master file using pydub.

    Returns the output path on success, or None if pydub/ffmpeg is unavailable
    so callers can gracefully serve individual clips instead.
    """
    valid_paths = [p for p in wav_paths if p and Path(p).exists()]
    if not valid_paths:
        return None

    try:
        from pydub import AudioSegment

        combined = AudioSegment.empty()
        silence = AudioSegment.silent(duration=pause_ms)
        for idx, path in enumerate(valid_paths):
            segment = AudioSegment.from_wav(path)
            if idx > 0:
                combined += silence
            combined += segment

        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        combined.export(str(target), format="wav")
        return str(target)
    except Exception as exc:
        logger.info("Skipping audio stitching (pydub/ffmpeg unavailable): %s", exc)
        return None

