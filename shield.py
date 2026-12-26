"""Sub-millisecond deterministic preflight shield for expressive TTS text.

Fixes the exact failure modes observed in KathaDirector's 32-take benchmark:
  1. Strips HTML / SSML / Markdown markup that can leak into audio.
  2. Strips unsupported tags (e.g., [YAWN]) and closing tags (</sad>, [/LAUGH]).
  3. Repairs unclosed valid emotion tags (e.g., '<angry ' -> '<angry>').
  4. Deduplicates conflicting emotion tags (prevents silent last-tag-wins flips).
  5. Splits >500-char passages at sentence boundaries while carrying the active
     emotion tag into every chunk.
"""

from __future__ import annotations

import re
import time
from typing import Any

ALLOWED_EMOTION_TAGS: tuple[str, ...] = (
    "<happy>",
    "<sad>",
    "<angry>",
    "<fear>",
    "<confused>",
    "<lust>",
    "<whisper>",
    "<shout>",
)
ALLOWED_EMOTION_NAMES: set[str] = {t.strip("<>") for t in ALLOWED_EMOTION_TAGS}

ALLOWED_SOUND_TAGS: tuple[str, ...] = (
    "[LAUGH]",
    "[CRY]",
    "[SIGH]",
    "[COUGH]",
)
ALLOWED_SOUND_SET: set[str] = set(ALLOWED_SOUND_TAGS)

_UNCLOSED_EMOTION_RE = re.compile(
    r"<(" + "|".join(sorted(ALLOWED_EMOTION_NAMES)) + r")(?=\s+[^>\n])",
    flags=re.IGNORECASE,
)
_CLOSING_TAG_RE = re.compile(r"</[a-zA-Z0-9_\-\u0900-\u0DFF]+>|\[/[a-zA-Z0-9_\-]+\]")
_ANGLE_TAG_RE = re.compile(r"<[^>]{1,64}>")
_SQUARE_TAG_RE = re.compile(r"\[[^\]]{1,32}\]")
_MARKDOWN_RE = re.compile(r"\*\*|\*|__|_|`")


def shield_text(text: str, max_chars: int = 500) -> dict[str, Any]:
    """Deterministically sanitize a TTS prompt and split to <= max_chars chunks.

    Returns:
        {
            "original": str,
            "shielded": str,
            "chunks": list[str],
            "actions": list[str],
            "changed": bool,
            "elapsed_ms": float,
        }
    """
    t0 = time.perf_counter()
    original = text or ""
    s = original
    actions: list[str] = []

    # 1. Repair unclosed valid emotion tags (e.g., "<angry Why..." -> "<angry> Why...")
    def _repair_unclosed(match: re.Match[str]) -> str:
        name = match.group(1).lower()
        actions.append(f"Repaired unclosed tag '<{name}' -> '<{name}>'")
        return f"<{name}>"

    s = _UNCLOSED_EMOTION_RE.sub(_repair_unclosed, s)

    # 2. Strip closing tags (e.g., "</sad>", "[/LAUGH]")
    def _strip_closing(match: re.Match[str]) -> str:
        actions.append(f"Stripped closing tag '{match.group(0)}'")
        return " "

    s = _CLOSING_TAG_RE.sub(_strip_closing, s)

    # 3. Filter angle-bracket tags: keep valid emotion tags (max 1 per line)
    emotion_seen = False

    def _filter_angle(match: re.Match[str]) -> str:
        nonlocal emotion_seen
        raw = match.group(0)
        low = raw.lower().strip()
        if low in ALLOWED_EMOTION_TAGS:
            if emotion_seen:
                actions.append(f"Dropped conflicting emotion tag '{raw}' (kept first)")
                return " "
            emotion_seen = True
            return low
        actions.append(f"Stripped unsupported tag '{raw}'")
        return " "

    s = _ANGLE_TAG_RE.sub(_filter_angle, s)

    # 4. Filter square-bracket tags: keep only the 4 valid sound tags
    def _filter_square(match: re.Match[str]) -> str:
        raw = match.group(0)
        up = raw.upper().strip()
        if up in ALLOWED_SOUND_SET:
            return up
        actions.append(f"Stripped unsupported tag '{raw}'")
        return " "

    s = _SQUARE_TAG_RE.sub(_filter_square, s)

    # 5. Strip stray markdown formatting chars
    if _MARKDOWN_RE.search(s):
        s = _MARKDOWN_RE.sub("", s)
        actions.append("Stripped markdown formatting characters")

    s = re.sub(r"\s+", " ", s).strip()

    # 6. Tag-balanced chunking to <= max_chars
    chunks = _chunk_with_active_tag(s, max_chars=max_chars)
    if len(chunks) > 1:
        actions.append(f"Split into {len(chunks)} tag-balanced chunks (<= {max_chars} chars)")

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 3)
    return {
        "original": original,
        "shielded": s,
        "chunks": chunks,
        "actions": actions,
        "changed": s != original.strip() or len(chunks) > 1,
        "elapsed_ms": elapsed_ms,
    }


def _chunk_with_active_tag(text: str, max_chars: int = 500) -> list[str]:
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    # Identify leading emotion tag to propagate across chunks
    active_tag = ""
    for tag in ALLOWED_EMOTION_TAGS:
        if text.lower().startswith(tag):
            active_tag = tag
            text = text[len(tag) :].strip()
            break

    prefix = f"{active_tag} " if active_tag else ""
    budget = max(40, max_chars - len(prefix))

    sentences = re.split(r"(?<=[.!?।])\s+", text)
    chunks: list[str] = []
    cur = ""
    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        if len(sent) > budget:
            for word in sent.split():
                if not cur:
                    cur = word[:budget]
                elif len(cur) + 1 + len(word) <= budget:
                    cur = f"{cur} {word}"
                else:
                    chunks.append(f"{prefix}{cur}".strip())
                    cur = word[:budget]
        elif not cur:
            cur = sent
        elif len(cur) + 1 + len(sent) <= budget:
            cur = f"{cur} {sent}"
        else:
            chunks.append(f"{prefix}{cur}".strip())
            cur = sent
    if cur:
        chunks.append(f"{prefix}{cur}".strip())
    return chunks
