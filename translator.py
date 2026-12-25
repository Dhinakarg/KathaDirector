"""Translation helper using Sarvam Translate (mayura:v1).

Preserves expressive emotion/sound tags (e.g., <whisper>, [LAUGH]) while
translating the spoken script into any of the supported Indian languages.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from tts_client import get_client

logger = logging.getLogger(__name__)

_TAG_PREFIX_RE = re.compile(r"^((?:</?[a-zA-Z_]+>|\[/?[a-zA-Z_]+\]|\s)+)")
_TAG_SUFFIX_RE = re.compile(r"((?:</?[a-zA-Z_]+>|\[/?[a-zA-Z_]+\]|\s)+)$")


def translate_scene_text(
    text: str,
    source_language_code: str,
    target_language_code: str,
    model: str = "mayura:v1",
) -> dict[str, Any]:
    """Translate a single tagged scene line while keeping leading/trailing tags intact."""
    raw = (text or "").strip()
    if not raw:
        return {"ok": False, "translated_text": "", "error": "Input text is empty."}

    if source_language_code == target_language_code:
        return {"ok": True, "translated_text": raw, "error": None}

    prefix_match = _TAG_PREFIX_RE.match(raw)
    prefix = prefix_match.group(1) if prefix_match else ""
    remainder = raw[len(prefix) :]

    suffix_match = _TAG_SUFFIX_RE.search(remainder)
    suffix = suffix_match.group(1) if suffix_match else ""
    body = remainder[: len(remainder) - len(suffix)].strip() if suffix else remainder.strip()

    if not body:
        return {"ok": True, "translated_text": raw, "error": None}

    try:
        client = get_client(timeout=60)
        response = client.text.translate(
            input=body,
            source_language_code=source_language_code or "auto",
            target_language_code=target_language_code,
            model=model,
            mode="formal",
            output_script="fully-native",
        )
        translated_body = (
            str(response.get("translated_text", "") or "")
            if isinstance(response, dict)
            else str(getattr(response, "translated_text", "") or "")
        ).strip()
        if not translated_body:
            raise ValueError("Empty translation returned.")

        rebuilt = f"{prefix.strip()} {translated_body} {suffix.strip()}".strip()
        rebuilt = re.sub(r"\s+", " ", rebuilt)
        return {"ok": True, "translated_text": rebuilt, "error": None}
    except Exception as exc:
        logger.exception("Translation failed (%s -> %s): %s", source_language_code, target_language_code, exc)
        return {"ok": False, "translated_text": raw, "error": f"{type(exc).__name__}: {exc}"}

