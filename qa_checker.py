"""QA checker using Sarvam Saaras speech-to-text.

Transcribes generated WAV clips back to text to detect literal tag leakage
and compute a word-overlap score against the cleaned input script.
"""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from tts_client import get_client

load_dotenv()

logger = logging.getLogger(__name__)

MONITORED_TAG_WORDS: tuple[str, ...] = (
    "laugh",
    "cry",
    "sigh",
    "cough",
    "whisper",
    "happy",
    "sad",
    "angry",
    "fear",
    "shout",
    "confused",
    "lust",
)

_ALL_TAGS_RE = re.compile(r"</?[a-zA-Z_]+>|\[/?[a-zA-Z_]+\]")
_WORD_RE = re.compile(r"[\w\u0900-\u0DFF]+", flags=re.UNICODE)


def strip_tags(text: str) -> str:
    """Remove angle-bracket and square-bracket tags from a script string."""
    cleaned = _ALL_TAGS_RE.sub(" ", text or "")
    return re.sub(r"\s+", " ", cleaned).strip()


def _extract_tags_used(text: str) -> set[str]:
    """Return lowercase tag word names present inside <...> or [...] in the input."""
    found: set[str] = set()
    for match in _ALL_TAGS_RE.findall(text or ""):
        token = match.strip("<>/[]").lower()
        if token in MONITORED_TAG_WORDS:
            found.add(token)
    return found


def _tokenize(text: str) -> list[str]:
    """Tokenize Unicode text (supports Latin and Indic scripts)."""
    return [tok.lower() for tok in _WORD_RE.findall(text or "")]


def detect_tag_leakage(input_text: str, transcript: str) -> list[str]:
    """Detect monitored tag words spoken aloud in the STT transcript.

    Only flags a word if it appeared as a tag in `input_text` and did NOT appear
    as a regular prose word outside tags in `input_text`.
    """
    tags_in_input = _extract_tags_used(input_text)
    if not tags_in_input:
        # Still catch common bracketed tags even if invalid/unusual tags were tested
        candidate_words = set(MONITORED_TAG_WORDS)
        prose_tokens = set(_tokenize(strip_tags(input_text)))
        transcript_tokens = set(_tokenize(transcript))
        return sorted(
            w for w in candidate_words if w in transcript_tokens and w not in prose_tokens
        )

    prose_tokens = set(_tokenize(strip_tags(input_text)))
    transcript_tokens = set(_tokenize(transcript))
    leaked = [
        word
        for word in sorted(tags_in_input)
        if word in transcript_tokens and word not in prose_tokens
    ]
    return leaked


def compute_word_overlap(input_text: str, transcript: str) -> float:
    """Compute recall-style word overlap between cleaned input text and transcript."""
    input_tokens = _tokenize(strip_tags(input_text))
    if not input_tokens:
        return 1.0 if not _tokenize(transcript) else 0.0

    input_set = set(input_tokens)
    transcript_set = set(_tokenize(transcript))
    if not input_set:
        return 1.0
    overlap = len(input_set & transcript_set) / len(input_set)
    return round(overlap, 3)


def _edit_alignment(ref: list[str], hyp: list[str]) -> tuple[int, int, int]:
    """Return (substitutions, deletions, insertions) via Levenshtein DP."""
    m, n = len(ref), len(hyp)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m + 1):
        dp[i][0] = i
    for j in range(n + 1):
        dp[0][j] = j

    for i in range(1, m + 1):
        for j in range(1, n + 1):
            cost = 0 if ref[i - 1] == hyp[j - 1] else 1
            dp[i][j] = min(
                dp[i - 1][j] + 1,          # deletion
                dp[i][j - 1] + 1,          # insertion
                dp[i - 1][j - 1] + cost,   # substitution / match
            )

    subs = dels = ins = 0
    i, j = m, n
    while i > 0 or j > 0:
        if i > 0 and j > 0 and ref[i - 1] == hyp[j - 1] and dp[i][j] == dp[i - 1][j - 1]:
            i -= 1
            j -= 1
        elif i > 0 and j > 0 and dp[i][j] == dp[i - 1][j - 1] + 1:
            subs += 1
            i -= 1
            j -= 1
        elif i > 0 and dp[i][j] == dp[i - 1][j] + 1:
            dels += 1
            i -= 1
        else:
            ins += 1
            j -= 1
    return subs, dels, ins


def compute_wer_cer(input_text: str, transcript: str) -> dict[str, Any]:
    """Compute standard WER, CER, and word-level (S/D/I) counts."""
    ref_words = _tokenize(strip_tags(input_text))
    hyp_words = _tokenize(transcript)
    subs, dels, ins = _edit_alignment(ref_words, hyp_words)
    wer = (subs + dels + ins) / max(1, len(ref_words))

    ref_chars = list("".join(ref_words))
    hyp_chars = list("".join(hyp_words))
    c_subs, c_dels, c_ins = _edit_alignment(ref_chars, hyp_chars)
    cer = (c_subs + c_dels + c_ins) / max(1, len(ref_chars))

    return {
        "wer": round(wer, 3),
        "cer": round(cer, 3),
        "substitutions": subs,
        "deletions": dels,
        "insertions": ins,
    }


def check_audio(
    wav_path: str,
    original_text: str,
    language_code: str = "hi-IN",
    stt_model: str | None = None,
) -> dict[str, Any]:
    """Transcribe a WAV clip with Saaras STT and check for tag leakage & drops.

    Returns:
        {
            "transcript": str,
            "tag_leak_detected": bool,
            "leaked_tags": list[str],
            "word_overlap_ratio": float,
            "error": str | None,
        }
    """
    path = Path(wav_path)
    if not path.exists():
        return {
            "transcript": "",
            "tag_leak_detected": False,
            "leaked_tags": [],
            "word_overlap_ratio": 0.0,
            "error": f"Audio file not found: {wav_path}",
        }

    model_name = stt_model or os.getenv("SARVAM_STT_MODEL", "saaras:v3")

    try:
        client = get_client(timeout=90)
        with path.open("rb") as audio_file:
            response = client.speech_to_text.transcribe(
                file=audio_file,
                model=model_name,
                language_code=language_code,
            )

        transcript = ""
        if isinstance(response, dict):
            transcript = str(response.get("transcript", "") or "")
        else:
            transcript = str(getattr(response, "transcript", "") or "")

        leaked_tags = detect_tag_leakage(original_text, transcript)
        overlap = compute_word_overlap(original_text, transcript)

        return {
            "transcript": transcript.strip(),
            "tag_leak_detected": len(leaked_tags) > 0,
            "leaked_tags": leaked_tags,
            "word_overlap_ratio": overlap,
            "error": None,
        }
    except Exception as exc:
        logger.exception("Saaras STT check failed for %s: %s", wav_path, exc)
        return {
            "transcript": "",
            "tag_leak_detected": False,
            "leaked_tags": [],
            "word_overlap_ratio": 0.0,
            "error": f"{type(exc).__name__}: {exc}",
        }

