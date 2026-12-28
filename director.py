"""Script director powered by Sarvam 105B.

Converts a raw story or ad idea into a JSON list of expressive, native-script
scenes directed exclusively with the 12 supported emotion/sound tags. Includes
a deterministic fallback chunker when the LLM call fails or returns invalid JSON.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import Any

from dotenv import load_dotenv

from tts_client import ALL_VOICE_IDS, VOICES_BY_CATEGORY, get_client

load_dotenv()

logger = logging.getLogger(__name__)

MAX_LINE_CHARS = 450

TOKEN_FACTORY_MODELS: dict[str, str] = {
    "gemma4": "Gemma 4 (Token Factory — fast)",
    "glm5.3-flash": "GLM-5.3 Flash (Token Factory)",
}

DIRECTOR_MODELS: dict[str, str] = {
    "sarvam-105b": "Sarvam 105B (default)",
    **TOKEN_FACTORY_MODELS,
}

ALLOWED_EMOTION_TAGS: list[str] = [
    "<happy>",
    "<sad>",
    "<angry>",
    "<fear>",
    "<confused>",
    "<lust>",
    "<whisper>",
    "<shout>",
]

ALLOWED_SOUND_TAGS: list[str] = [
    "[LAUGH]",
    "[CRY]",
    "[SIGH]",
    "[COUGH]",
]

ALLOWED_TAGS: set[str] = set(ALLOWED_EMOTION_TAGS + ALLOWED_SOUND_TAGS)

_ANGLE_TAG_RE = re.compile(r"</?[a-zA-Z_]+>")
_SQUARE_TAG_RE = re.compile(r"\[/?[a-zA-Z_]+\]")

DEFAULT_VOICE_BY_LANG: dict[str, str] = {
    "hi-IN": "roopa_hi_companion",
    "en-IN": "chandrika_en_stories",
    "ta-IN": "gokul_ta_narration",
    "te-IN": "kavitha_te_narration",
    "kn-IN": "suchitra_kn_narration",
    "mr-IN": "mrunal_mr_narration",
    "pa-IN": "harpreet_pa_narration",
    "bn-IN": "bimal_bn_suspense",
    "gu-IN": "pooja_gu_conversational",
    "ml-IN": "gokul_ta_narration",
    "od-IN": "roopa_hi_companion",
}


def _default_voice_list_text() -> str:
    lines = []
    for category, voices in VOICES_BY_CATEGORY.items():
        ids = ", ".join(v["id"] for v in voices)
        lines.append(f"- {category}: {ids}")
    return "\n".join(lines)


def _sanitize_tags(text: str) -> str:
    """Keep only the 12 allowed emotion/sound tags and collapse extra spaces."""

    def _keep_angle(match: re.Match[str]) -> str:
        tag = match.group(0).lower()
        return tag if tag in ALLOWED_TAGS else ""

    def _keep_square(match: re.Match[str]) -> str:
        tag = match.group(0).upper()
        return tag if tag in ALLOWED_TAGS else ""

    # Keep only the first emotion tag if the LLM stacked multiple conflicting emotion tags
    emotion_seen = False

    def _dedupe_emotion(match: re.Match[str]) -> str:
        nonlocal emotion_seen
        tag = match.group(0).lower()
        if tag in ALLOWED_EMOTION_TAGS:
            if emotion_seen:
                return ""
            emotion_seen = True
        return tag

    cleaned = _ANGLE_TAG_RE.sub(_keep_angle, text)
    cleaned = _SQUARE_TAG_RE.sub(_keep_square, cleaned)
    cleaned = _ANGLE_TAG_RE.sub(_dedupe_emotion, cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _split_to_char_limit(text: str, max_chars: int = MAX_LINE_CHARS) -> list[str]:
    """Split a long string into chunks no longer than max_chars."""
    text = text.strip()
    if len(text) <= max_chars:
        return [text] if text else []

    sentences = re.split(r"(?<=[.!?।])\s+", text)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        if len(sentence) > max_chars:
            # Hard wrap very long single sentences on word boundaries
            words = sentence.split()
            for word in words:
                if not current:
                    current = word[:max_chars]
                elif len(current) + 1 + len(word) <= max_chars:
                    current = f"{current} {word}"
                else:
                    chunks.append(current)
                    current = word[:max_chars]
        elif not current:
            current = sentence
        elif len(current) + 1 + len(sentence) <= max_chars:
            current = f"{current} {sentence}"
        else:
            chunks.append(current)
            current = sentence

    if current:
        chunks.append(current)
    return chunks


def _extract_json_array(raw_content: str) -> list[dict[str, Any]]:
    """Extract a JSON list from an LLM completion, stripping optional markdown fences."""
    content = raw_content.strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*", "", content)
        content = re.sub(r"\s*```$", "", content)

    try:
        parsed = json.loads(content)
        if isinstance(parsed, list):
            return parsed
        if isinstance(parsed, dict) and isinstance(parsed.get("scenes"), list):
            return parsed["scenes"]
    except json.JSONDecodeError:
        pass

    # Attempt to locate the first JSON object or array in the text
    start_obj = content.find("{")
    end_obj = content.rfind("}")
    if start_obj != -1 and end_obj != -1 and end_obj > start_obj:
        try:
            parsed_obj = json.loads(content[start_obj : end_obj + 1])
            if isinstance(parsed_obj, dict) and isinstance(parsed_obj.get("scenes"), list):
                return parsed_obj["scenes"]
        except json.JSONDecodeError:
            pass

    start = content.find("[")
    end = content.rfind("]")
    if start != -1 and end != -1 and end > start:
        try:
            parsed = json.loads(content[start : end + 1])
            if isinstance(parsed, list):
                return parsed
        except json.JSONDecodeError:
            pass

    # Tolerant fallback: extract individual `"text": "..."` values if JSON had minor key typos
    texts = re.findall(r'"text"\s*:\s*"((?:[^"\\]|\\.)*)"', content)
    if texts:
        notes = re.findall(r'"direction_note"\s*:\s*"((?:[^"\\]|\\.)*)"', content)
        return [
            {
                "scene": i + 1,
                "text": t.replace('\\"', '"').replace("\\n", " "),
                "direction_note": (notes[i].replace('\\"', '"') if i < len(notes) else ""),
            }
            for i, t in enumerate(texts)
        ]

    raise ValueError("LLM response did not contain a valid JSON list of scenes.")


def fallback_chunk_script(
    idea: str,
    language_code: str = "hi-IN",
    default_speaker: str | None = None,
) -> list[dict[str, Any]]:
    """Deterministic fallback chunker used when Sarvam 105B is unavailable or invalid."""
    speaker = default_speaker or DEFAULT_VOICE_BY_LANG.get(language_code, "roopa_hi_companion")
    raw_chunks = _split_to_char_limit(idea, max_chars=MAX_LINE_CHARS - 12)
    if not raw_chunks:
        raw_chunks = ["Please provide a story or ad idea to direct."]

    scenes: list[dict[str, Any]] = []
    for idx, chunk in enumerate(raw_chunks, start=1):
        lower = chunk.lower()
        if any(w in lower for w in ("dark", "ghost", "shadow", "fear", "रात", "डर", "अंधेरा")):
            prefix = "<fear> "
            note = "Suspenseful delivery (fallback chunker)"
        elif any(w in lower for w in ("whisper", "secret", "quiet", "राज", "चुप")):
            prefix = "<whisper> "
            note = "Intimate whispered tone (fallback chunker)"
        elif any(w in lower for w in ("offer", "hurry", "buy", "happy", "खुश", "बधाई")):
            prefix = "<happy> "
            note = "Upbeat promotional delivery (fallback chunker)"
        elif any(w in lower for w in ("sad", "sorry", "lost", "दुख", "अलविदा")):
            prefix = "<sad> "
            note = "Reflective, gentle tone (fallback chunker)"
        else:
            prefix = ""
            note = "Natural narration (fallback chunker)"

        text = f"{prefix}{chunk}".strip()
        if len(text) > MAX_LINE_CHARS:
            text = text[:MAX_LINE_CHARS].rstrip()

        scenes.append(
            {
                "scene": idx,
                "speaker": speaker,
                "language_code": language_code,
                "text": text,
                "direction_note": note,
            }
        )
    return scenes


def _normalize_scenes(
    raw_scenes: list[dict[str, Any]],
    language_code: str,
    default_speaker: str | None = None,
) -> list[dict[str, Any]]:
    """Validate tags, character limits, and schema for directed scenes."""
    fallback_speaker = default_speaker or DEFAULT_VOICE_BY_LANG.get(
        language_code, "roopa_hi_companion"
    )
    normalized: list[dict[str, Any]] = []
    scene_num = 1

    for item in raw_scenes:
        if not isinstance(item, dict):
            continue
        raw_text = str(item.get("text", "")).strip()
        if not raw_text:
            continue

        cleaned_text = _sanitize_tags(raw_text)
        chunks = _split_to_char_limit(cleaned_text, max_chars=MAX_LINE_CHARS)
        raw_speaker = str(item.get("speaker") or "").strip()
        speaker = raw_speaker if raw_speaker in ALL_VOICE_IDS else fallback_speaker
        raw_lang = str(item.get("language_code") or "").strip()
        lang = raw_lang if "-" in raw_lang else language_code
        note = str(item.get("direction_note") or "").strip()

        for chunk in chunks:
            normalized.append(
                {
                    "scene": scene_num,
                    "speaker": speaker,
                    "language_code": lang,
                    "text": chunk,
                    "direction_note": note,
                }
            )
            scene_num += 1

    return normalized


def direct_script(
    idea: str,
    language_code: str = "hi-IN",
    style: str = "Audio Drama",
    default_speaker: str | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    """Use Sarvam 105B or a Token Factory open-weight model to direct tagged scenes.

    Returns:
        {
            "scenes": list[dict],
            "used_fallback": bool,
            "error": str | None,
            "raw_response": str | None,
            "model_used": str,
            "latency_ms": int,
        }
    """
    idea = (idea or "").strip()
    if not idea:
        return {
            "scenes": [],
            "used_fallback": False,
            "error": "Please enter a story or ad idea first.",
            "raw_response": None,
            "model_used": "",
            "latency_ms": 0,
        }

    llm_model = (model or os.getenv("SARVAM_LLM_MODEL", "sarvam-105b")).strip()
    if llm_model not in DIRECTOR_MODELS:
        llm_model = "sarvam-105b"
    t0 = time.perf_counter()
    system_prompt = (
        "You are KathaDirector, an Indian audio drama and ad voice director.\n"
        "Output ONLY a JSON object: {\"scenes\": [...]}\n"
        "Always write 2 to 4 short spoken lines covering the full beat.\n"
        "Each scene object has keys: scene (int), speaker (str), language_code (str), "
        "text (str), direction_note (str).\n"
        f"- Every 'text' MUST be <= {MAX_LINE_CHARS} chars in native Indic script (never romanized).\n"
        f"- Place at most 1 emotion tag per line (never stack two emotion tags like <whisper> <fear>). Allowed emotion tags: {', '.join(ALLOWED_EMOTION_TAGS)}\n"
        f"- Optional sound tags: {', '.join(ALLOWED_SOUND_TAGS)}\n"
        "- Match the emotion to the story mood (e.g., never use <happy> in a horror/suspense scene).\n"
        "- Never use closing tags like </sad>.\n"
        "- Example text: \"<whisper> चुप रहो... बाहर कोई है।\"\n"
    )
    user_prompt = (
        f"Format: {style} | language_code: {language_code} | "
        f"default speaker: {default_speaker or DEFAULT_VOICE_BY_LANG.get(language_code, 'roopa_hi_companion')}\n"
        f"Idea: {idea}"
    )

    try:
        client = get_client(timeout=90)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        if llm_model in TOKEN_FACTORY_MODELS:
            completion = client.chat.completions_v2(
                model=llm_model,
                messages=messages,
                temperature=0.4,
                max_tokens=2000,
                response_format={"type": "json_object"},
            )
        else:
            completion = client.chat.completions(
                model=llm_model,
                messages=messages,
                temperature=0.5,
                reasoning_effort="low",
                max_tokens=8000,
                response_format={"type": "json_object"},
            )

        # Support both object and dict SDK response shapes
        choices = getattr(completion, "choices", None)
        if choices is None and isinstance(completion, dict):
            choices = completion.get("choices")
        if not choices:
            raise ValueError(f"Empty choices returned from {llm_model}.")

        first = choices[0]
        message = getattr(first, "message", None)
        if message is None and isinstance(first, dict):
            message = first.get("message")
        content = getattr(message, "content", None)
        if content is None and isinstance(message, dict):
            content = message.get("content")
        if not content:
            raise ValueError(f"Empty message content returned from {llm_model}.")

        raw_scenes = _extract_json_array(str(content))
        scenes = _normalize_scenes(raw_scenes, language_code, default_speaker)
        if not scenes:
            raise ValueError("Parsed scene list was empty after validation.")

        return {
            "scenes": scenes,
            "used_fallback": False,
            "error": None,
            "raw_response": str(content),
            "model_used": llm_model,
            "latency_ms": round((time.perf_counter() - t0) * 1000),
        }
    except Exception as exc:
        logger.warning("Director (%s) failed, using fallback chunker: %s", llm_model, exc)
        scenes = fallback_chunk_script(idea, language_code, default_speaker)
        return {
            "scenes": scenes,
            "used_fallback": True,
            "error": f"{type(exc).__name__}: {exc}",
            "raw_response": None,
            "model_used": llm_model,
            "latency_ms": round((time.perf_counter() - t0) * 1000),
        }

