"""Acoustic Truth Engine for KathaDirector.

Uses standard-library `wave` + `numpy` (zero extra dependencies, zero API credits)
to extract objective signal metrics from generated WAV clips:
  - duration_s, sample_rate, channels
  - rms_dbfs, peak_dbfs, clipping_detected
  - leading_silence_ms, trailing_silence_ms, silence_ratio
  - whisper_fade_db (energy drift: last 30% RMS minus first 30% RMS)
  - breathiness_ratio (high-frequency spectral ratio via FFT)
  - energy_envelope (40 downsampled normalized RMS bars for UI plots)
  - cross-take variance stats grouped by prompt ID
"""

from __future__ import annotations

import math
import statistics
import wave
from pathlib import Path
from typing import Any

import numpy as np


def _read_wav_mono(wav_path: str | Path) -> tuple[np.ndarray, int, int] | None:
    path = Path(wav_path)
    if not path.exists():
        return None
    try:
        with wave.open(str(path), "rb") as wf:
            n_channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            n_frames = wf.getnframes()
            raw = wf.readframes(n_frames)

        if n_frames == 0 or framerate == 0:
            return None

        if sampwidth == 2:
            samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        elif sampwidth == 1:
            samples = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
        elif sampwidth == 4:
            samples = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
        else:
            return None

        if n_channels > 1:
            samples = samples.reshape(-1, n_channels).mean(axis=1)
        return samples, framerate, n_channels
    except Exception:
        return None


def _to_dbfs(value: float) -> float:
    return round(20.0 * math.log10(max(value, 1e-6)), 2)


def analyze_wav(wav_path: str | Path, char_count: int = 0, bins: int = 48) -> dict[str, Any]:
    """Compute objective acoustic metrics for a single WAV file."""
    loaded = _read_wav_mono(wav_path)
    if loaded is None:
        return {"ok": False, "error": "Unable to read WAV"}

    samples, sr, channels = loaded
    n = len(samples)
    duration_s = n / sr

    abs_s = np.abs(samples)
    peak = float(np.max(abs_s))
    rms = float(np.sqrt(np.mean(samples ** 2)))
    rms_dbfs = _to_dbfs(rms)
    peak_dbfs = _to_dbfs(peak)
    clipping = bool(np.sum(abs_s >= 0.99) >= max(3, int(0.0002 * n)))

    # Silence framing (20ms windows)
    win = max(1, int(sr * 0.02))
    n_wins = n // win
    if n_wins > 0:
        framed = samples[: n_wins * win].reshape(n_wins, win)
        win_rms = np.sqrt(np.mean(framed ** 2, axis=1))
        thresh = max(0.004, rms * 0.12)
        silent_mask = win_rms < thresh
        silence_ratio = round(float(np.mean(silent_mask)), 3)

        active_idx = np.where(~silent_mask)[0]
        if len(active_idx) > 0:
            leading_silence_ms = int(active_idx[0] * 20)
            trailing_silence_ms = int((n_wins - 1 - active_idx[-1]) * 20)
        else:
            leading_silence_ms = int(duration_s * 1000)
            trailing_silence_ms = int(duration_s * 1000)
    else:
        silence_ratio = 0.0
        leading_silence_ms = 0
        trailing_silence_ms = 0

    # Whisper-fade energy drift: last 30% RMS vs first 30% RMS (in dB)
    # Positive drift (> +2.5 dB) suggests voice grew louder / drifted out of whisper
    seg = max(1, int(n * 0.30))
    first_rms = float(np.sqrt(np.mean(samples[:seg] ** 2)))
    last_rms = float(np.sqrt(np.mean(samples[-seg:] ** 2)))
    whisper_fade_db = round(_to_dbfs(last_rms) - _to_dbfs(first_rms), 2)

    # High-frequency breathiness ratio (> 3 kHz energy / total energy)
    try:
        max_fft = min(n, sr * 6)
        spec = np.abs(np.fft.rfft(samples[:max_fft])) ** 2
        freqs = np.fft.rfftfreq(max_fft, d=1.0 / sr)
        total_e = float(np.sum(spec)) + 1e-12
        hf_e = float(np.sum(spec[freqs >= 3000.0]))
        breathiness_ratio = round(hf_e / total_e, 4)
    except Exception:
        breathiness_ratio = 0.0

    # Downsampled energy envelope for clean UI waveform plots
    bin_size = max(1, n // bins)
    trimmed = samples[: bin_size * bins].reshape(bins, bin_size)
    env_rms = np.sqrt(np.mean(trimmed ** 2, axis=1))
    env_max = float(np.max(env_rms)) or 1.0
    envelope = [round(float(v / env_max), 3) for v in env_rms]

    # Characters per second (useful proxy for detecting skipped tags / rushed audio)
    chars_per_sec = round(char_count / duration_s, 2) if (char_count > 0 and duration_s > 0.1) else 0.0

    anomalies: list[str] = []
    if clipping:
        anomalies.append("Peak clipping detected")
    if trailing_silence_ms < 20 and duration_s > 0.5:
        anomalies.append("Abrupt end (possible cutoff)")
    if leading_silence_ms > 500:
        anomalies.append(f"Long lead silence ({leading_silence_ms} ms)")

    return {
        "ok": True,
        "duration_s": round(duration_s, 2),
        "sample_rate": sr,
        "channels": channels,
        "rms_dbfs": rms_dbfs,
        "peak_dbfs": peak_dbfs,
        "clipping_detected": clipping,
        "leading_silence_ms": leading_silence_ms,
        "trailing_silence_ms": trailing_silence_ms,
        "silence_ratio": silence_ratio,
        "whisper_fade_db": whisper_fade_db,
        "breathiness_ratio": breathiness_ratio,
        "chars_per_sec": chars_per_sec,
        "envelope": envelope,
        "anomalies": anomalies,
    }


def compute_cross_take_stats(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compute duration/loudness/latency variance across multi-take prompt IDs."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in records:
        groups.setdefault(str(r.get("id", "")), []).append(r)

    stats: list[dict[str, Any]] = []
    for pid, items in groups.items():
        if len(items) < 2:
            continue
        durations = [
            it["acoustics"]["duration_s"]
            for it in items
            if it.get("acoustics", {}).get("ok")
        ]
        rms_vals = [
            it["acoustics"]["rms_dbfs"]
            for it in items
            if it.get("acoustics", {}).get("ok")
        ]
        latencies = [it.get("latency_ms", 0) for it in items if it.get("ok")]

        dur_spread = round(max(durations) - min(durations), 2) if len(durations) >= 2 else 0.0
        dur_std = round(statistics.pstdev(durations), 2) if len(durations) >= 2 else 0.0
        rms_spread = round(max(rms_vals) - min(rms_vals), 2) if len(rms_vals) >= 2 else 0.0
        lat_avg = int(sum(latencies) / len(latencies)) if latencies else 0

        stability = "High"
        if dur_spread >= 1.2 or rms_spread >= 3.0:
            stability = "Flaky"
        elif dur_spread >= 0.6 or rms_spread >= 1.8:
            stability = "Moderate"

        stats.append(
            {
                "id": pid,
                "category": items[0].get("category", ""),
                "language_code": items[0].get("language_code", ""),
                "speaker": items[0].get("speaker", ""),
                "takes": len(items),
                "duration_min_s": min(durations) if durations else 0.0,
                "duration_max_s": max(durations) if durations else 0.0,
                "duration_spread_s": dur_spread,
                "duration_std_s": dur_std,
                "rms_spread_db": rms_spread,
                "latency_avg_ms": lat_avg,
                "stability": stability,
            }
        )

    stats.sort(key=lambda x: x["duration_spread_s"], reverse=True)
    return stats

