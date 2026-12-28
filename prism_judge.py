"""Sarvam Prism (System-1 Decision Model) helper for KathaDirector.

Uses `sarvam-prism` via `client.decisions.create(...)` for ultra-low-cost
(output_tokens=0) structured decisions:
  1. `suggest_emotion_tag(text)`: Picks the best of the 8 supported TTS emotion
     tags plus an emotional intensity score (0-3) before synthesis.
  2. `judge_tts_take(expected_text, transcript)`: Classifies a TTS->STT
     round-trip as PASS / NORMALIZED / TAG_LEAK / CONTENT_ERROR.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from tts_client import get_client

logger = logging.getLogger(__name__)

PRISM_MODEL = "sarvam-prism"

EMOTION_CRITERIA: dict[str, str] = {
    "happy": "joyful, upbeat, celebratory, warm, cheerful",
    "sad": "sorrowful, grieving, heartbroken, melancholic, apologetic",
    "angry": "furious, outraged, confrontational, frustrated, stern",
    "fear": "scared, panicked, anxious, suspenseful, nervous",
    "confused": "puzzled, uncertain, questioning, disoriented",
    "lust": "romantic, seductive, intimate, breathless",
    "whisper": "secretive, quiet, hushed, confidential, late-night",
    "shout": "urgent, loud, yelling, calling out from a distance, dramatic",
}


def suggest_emotion_tag(text: str) -> dict[str, Any]:
    """Classify the best TTS emotion tag and intensity (0-3) using Sarvam Prism."""
    cleaned = (text or "").strip()
    if not cleaned:
        return {"ok": False, "error": "Please enter scene text first."}

    t0 = time.perf_counter()
    try:
        client = get_client(timeout=30)
        res = client.decisions.create(
            model=PRISM_MODEL,
            state={"scene_text": cleaned},
            questions={
                "emotion": {
                    "type": "choice",
                    "instructions": "Select the single best expressive TTS emotion tag for performing this spoken line.",
                    "criteria": EMOTION_CRITERIA,
                },
                "intensity": {
                    "type": "score",
                    "instructions": "Rate the emotional intensity required to deliver this line.",
                    "criteria": [
                        "Calm / neutral",
                        "Mild emotion",
                        "Strong clear emotion",
                        "Extreme / intense",
                    ],
                },
            },
        )
        latency_ms = round((time.perf_counter() - t0) * 1000)

        answers = getattr(res, "answers", {}) or {}
        emo = answers.get("emotion")
        inten = answers.get("intensity")
        usage = getattr(res, "usage", None)

        choice = getattr(emo, "choice", "happy")
        confidence = round(float(getattr(emo, "confidence", 0.0)), 3)
        probs = {
            k: round(float(v), 3)
            for k, v in (getattr(emo, "probabilities", {}) or {}).items()
        }
        intensity = round(float(getattr(inten, "score", 0.0)), 2) if inten else None

        return {
            "ok": True,
            "model": PRISM_MODEL,
            "emotion": choice,
            "tag": f"<{choice}>",
            "confidence": confidence,
            "probabilities": probs,
            "intensity": intensity,
            "input_tokens": getattr(usage, "input_tokens", 0) if usage else 0,
            "output_tokens": getattr(usage, "output_tokens", 0) if usage else 0,
            "latency_ms": latency_ms,
        }
    except Exception as exc:
        logger.warning("Sarvam Prism tag suggestion failed: %s", exc)
        return {
            "ok": False,
            "model": PRISM_MODEL,
            "error": f"{type(exc).__name__}: {exc}",
            "latency_ms": round((time.perf_counter() - t0) * 1000),
        }


def judge_tts_take(expected_text: str, transcript: str) -> dict[str, Any]:
    """Classify a TTS -> STT round-trip verdict using Sarvam Prism."""
    exp = (expected_text or "").strip()
    trans = (transcript or "").strip()
    if not exp or not trans:
        return {"ok": False, "error": "Both expected text and transcript are required."}

    t0 = time.perf_counter()
    try:
        client = get_client(timeout=30)
        res = client.decisions.create(
            model=PRISM_MODEL,
            state={"expected_script": exp, "stt_transcript": trans},
            questions={
                "verdict": {
                    "type": "choice",
                    "instructions": (
                        "Compare expected_script against stt_transcript from a TTS->STT QA check. "
                        "Ignore valid emotion tags like <whisper> or [LAUGH] in expected_script when they are NOT spoken aloud."
                    ),
                    "criteria": {
                        "PASS": "Spoken content matches the script accurately with no leaked tags.",
                        "NORMALIZED": "Same meaning, only script/number/transliteration normalization (e.g., '9'->'नौ' or 'order'->'ऑर्डर').",
                        "TAG_LEAK": "A markup/emotion/sound tag or angle bracket was read aloud as words (e.g., 'less than whisper', 'You're on').",
                        "CONTENT_ERROR": "Real words were dropped, hallucinated, or changed in meaning.",
                    },
                },
            },
        )
        latency_ms = round((time.perf_counter() - t0) * 1000)
        answers = getattr(res, "answers", {}) or {}
        v = answers.get("verdict")
        usage = getattr(res, "usage", None)

        return {
            "ok": True,
            "model": PRISM_MODEL,
            "verdict": getattr(v, "choice", "PASS"),
            "confidence": round(float(getattr(v, "confidence", 0.0)), 3),
            "probabilities": {
                k: round(float(val), 3)
                for k, val in (getattr(v, "probabilities", {}) or {}).items()
            },
            "input_tokens": getattr(usage, "input_tokens", 0) if usage else 0,
            "output_tokens": getattr(usage, "output_tokens", 0) if usage else 0,
            "latency_ms": latency_ms,
        }
    except Exception as exc:
        logger.warning("Sarvam Prism QA judgment failed: %s", exc)
        return {
            "ok": False,
            "model": PRISM_MODEL,
            "error": f"{type(exc).__name__}: {exc}",
            "latency_ms": round((time.perf_counter() - t0) * 1000),
        }
