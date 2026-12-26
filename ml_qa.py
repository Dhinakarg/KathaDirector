"""Lightweight, CPU-only ML anomaly scorer & unified QA score (0-100).

Uses pure `numpy` (robust median/MAD Z-score distance — zero GPU, zero heavy
dependencies, runs in <5ms inside Render's 512 MB free tier) to detect silent
acoustic outliers even when Saaras STT reports 0 tag leaks.
"""

from __future__ import annotations

from typing import Any

import numpy as np

FEATURE_KEYS: tuple[str, ...] = (
    "rms_dbfs",
    "whisper_fade_db",
    "breathiness_ratio",
    "chars_per_sec",
    "silence_ratio",
    "latency_ms",
)


def _extract_vector(record: dict[str, Any]) -> np.ndarray | None:
    a = record.get("acoustics") or {}
    if not a.get("ok"):
        return None
    try:
        return np.array(
            [
                float(a.get("rms_dbfs", 0.0)),
                float(a.get("whisper_fade_db", 0.0)),
                float(a.get("breathiness_ratio", 0.0)),
                float(a.get("chars_per_sec", 0.0)),
                float(a.get("silence_ratio", 0.0)),
                float(record.get("latency_ms", 0.0)),
            ],
            dtype=np.float64,
        )
    except Exception:
        return None


def score_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Enrich records in-place with `ml_anomaly_score`, `ml_flags`, and `qa_score`."""
    vecs: list[np.ndarray] = []
    indices: list[int] = []

    for i, r in enumerate(records):
        v = _extract_vector(r)
        if v is not None:
            vecs.append(v)
            indices.append(i)

    # Fit robust median / MAD baseline across the batch
    if len(vecs) >= 4:
        mat = np.vstack(vecs)
        medians = np.median(mat, axis=0)
        mads = np.median(np.abs(mat - medians), axis=0)
        scales = np.where(mads > 1e-6, 1.4826 * mads, np.std(mat, axis=0) + 1e-6)
    else:
        medians = np.zeros(len(FEATURE_KEYS), dtype=np.float64)
        scales = np.ones(len(FEATURE_KEYS), dtype=np.float64)

    for pos, idx in enumerate(indices):
        r = records[idx]
        z = np.abs((vecs[pos] - medians) / scales)
        # Clamp extreme z values for smooth 0-100 scaling
        rms_dist = float(np.sqrt(np.mean(np.minimum(z, 5.0) ** 2)))
        anomaly_score = int(round(min(100.0, (rms_dist / 3.0) * 100.0)))

        flags: list[str] = []
        for f_i, key in enumerate(FEATURE_KEYS):
            if z[f_i] >= 2.3:
                direction = "high" if vecs[pos][f_i] > medians[f_i] else "low"
                flags.append(f"{direction} {key.replace('_', ' ')}")

        r["ml_anomaly_score"] = anomaly_score
        r["ml_flags"] = flags
        r["qa_score"] = compute_qa_score(r)

    # Ensure records without acoustics still get a QA score
    for r in records:
        if "qa_score" not in r:
            r.setdefault("ml_anomaly_score", 0)
            r.setdefault("ml_flags", [])
            r["qa_score"] = compute_qa_score(r)

    return records


def compute_qa_score(record: dict[str, Any]) -> int:
    """Compute a unified 0-100 quality score (100 = flawless clip)."""
    if not record.get("ok"):
        return 0

    score = 100.0
    warnings = record.get("warnings") or []
    if warnings:
        score -= min(25.0, 12.0 * len(warnings))
    if record.get("tag_leak_detected"):
        score -= 35.0

    a = record.get("acoustics") or {}
    if a.get("ok"):
        drift = abs(float(a.get("whisper_fade_db", 0.0)))
        if record.get("category") == "whisper_fade" and drift > 2.0:
            score -= min(25.0, (drift - 1.5) * 8.0)
        if a.get("clipping_detected"):
            score -= 15.0

    anomaly = float(record.get("ml_anomaly_score", 0))
    if anomaly > 55:
        score -= min(18.0, (anomaly - 55) * 0.4)

    overlap = float(record.get("word_overlap_ratio", 1.0))
    # Skip harsh overlap penalty for expected code-mix / numeral expansion categories
    if record.get("category") not in {"code_mixed", "normalization"} and overlap < 0.85:
        score -= min(25.0, (0.85 - overlap) * 60.0)

    return max(0, min(100, int(round(score))))
