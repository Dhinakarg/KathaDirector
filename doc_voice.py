"""Voice dictation (Sarvam Dictate) & script document import (Sarvam Document AI)."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

from tts_client import get_client

logger = logging.getLogger(__name__)


def dictate_audio_bytes(
    audio_bytes: bytes,
    filename: str = "brief.wav",
    language_code: str = "hi-IN",
) -> dict[str, Any]:
    """Transcribe a voice brief into text using Sarvam Dictate."""
    if not audio_bytes:
        return {"ok": False, "text": "", "error": "Audio file is empty.", "product": "dictate"}

    try:
        client = get_client(timeout=60)
        response = client.dictate.transcribe(
            file=(filename, audio_bytes),
            language_code=language_code or "unknown",
        )
        text = ""
        if isinstance(response, dict):
            text = str(response.get("transcript") or response.get("text") or "").strip()
        else:
            text = str(
                getattr(response, "transcript", None)
                or getattr(response, "text", None)
                or ""
            ).strip()
        if not text:
            raise ValueError("Empty transcript returned from Dictate.")
        return {"ok": True, "text": text, "error": None, "product": "dictate"}
    except Exception as exc:
        logger.warning("Dictate API call failed: %s", exc)
        return {
            "ok": False,
            "text": "",
            "error": f"{type(exc).__name__}: {exc}",
            "product": "dictate",
        }


def parse_script_document(
    file_bytes: bytes,
    filename: str,
    language_code: str = "hi-IN",
    poll_timeout_s: int = 30,
) -> dict[str, Any]:
    """Extract text from a script file (.txt/.md directly, PDF/images via Sarvam Document AI)."""
    if not file_bytes:
        return {"ok": False, "text": "", "error": "Uploaded file is empty.", "product": "doc_ai"}

    ext = Path(filename or "").suffix.lower()
    if ext in {".txt", ".md"}:
        try:
            text = file_bytes.decode("utf-8", errors="replace").strip()
            return {"ok": True, "text": text[:2000], "error": None, "product": "local_text"}
        except Exception as exc:
            return {"ok": False, "text": "", "error": str(exc), "product": "local_text"}

    try:
        client = get_client(timeout=90)
        job = client.doc_ai.parse(
            file=[(filename or "script.pdf", file_bytes)],
            language=language_code,
            output_format="md",
        )
        job_id = (
            job.get("job_id")
            if isinstance(job, dict)
            else getattr(job, "job_id", None)
        )
        if not job_id:
            raise ValueError("Document AI did not return a job_id.")

        deadline = time.time() + poll_timeout_s
        while time.time() < deadline:
            status_obj = client.doc_ai.get_status(str(job_id))
            status = (
                status_obj.get("status")
                if isinstance(status_obj, dict)
                else getattr(status_obj, "status", "")
            )
            status_low = str(status or "").lower()
            if status_low in {"completed", "succeeded", "done"}:
                break
            if status_low in {"failed", "error"}:
                raise RuntimeError(f"Document AI job failed with status: {status}")
            time.sleep(1.5)

        results = client.doc_ai.get_results(str(job_id), format="md")
        extracted = ""
        if isinstance(results, dict):
            extracted = str(results.get("content") or results.get("markdown") or results.get("text") or "")
        else:
            extracted = str(
                getattr(results, "content", None)
                or getattr(results, "markdown", None)
                or getattr(results, "text", None)
                or results
            )
        extracted = extracted.strip()
        return {
            "ok": bool(extracted),
            "text": extracted[:2000],
            "error": None if extracted else "Document AI returned empty text.",
            "product": "doc_ai",
            "job_id": str(job_id),
        }
    except Exception as exc:
        logger.warning("Document AI parse failed: %s", exc)
        return {
            "ok": False,
            "text": "",
            "error": f"{type(exc).__name__}: {exc}",
            "product": "doc_ai",
        }
