"""Round 5 Controlled Engineering Experiments (DO NOT commit until user asks).

Implements the upgraded benchmark methodology:
  - Separates `api_ok` from `audio_qa_pass`
  - Reports both `sample_peak_dbfs` and 4x-oversampled `true_peak_dbfs`
  - Keeps `longest_consecutive_clip >= 3` AND reports isolated `full_scale_samples`
  - Computes 20ms-window VAD `active_speech_s`, `internal_pause_ms`, and `wpm`
  - Stamps every record with reproducibility metadata + `sha256` audio checksum

Research Questions:
  A. Speech-duration variability (S01-S05 x 5 takes + S01 x 5 at temperature=0.0)
  B. Emotion x speed interference (ES01-ES05 x 3 takes each)
  C. Text normalization: symbolic vs expanded (T01-T05) + enable_preprocessing=False on URL
  D. Multilingual Telugu phonetic consistency (M01-M05)

Outputs:
  benchmarks/round5_results.json
  benchmarks/ROUND5_CONTROLLED_REPORT.md
  benchmarks/audio_samples/round5/*.wav
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import time
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
load_dotenv(PROJECT_ROOT / ".env")

from qa_checker import check_audio
from tts_client import get_client

OUT_DIR = PROJECT_ROOT / "benchmarks" / "audio_samples" / "round5"
RESULTS_JSON = PROJECT_ROOT / "benchmarks" / "round5_results.json"
REPORT_MD = PROJECT_ROOT / "benchmarks" / "ROUND5_CONTROLLED_REPORT.md"

_CLIENT = None


def _client():
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = get_client(timeout=90)
    return _CLIENT


def _estimate_true_peak_dbfs(samples_f32: np.ndarray) -> float:
    """4x linear/cubic-like oversampled peak estimate using numpy FFT upsampling (capped length)."""
    if samples_f32.size == 0:
        return -100.0
    # Analyze around the loudest region (up to 4096 samples) for fast, accurate inter-sample peak
    idx = int(np.argmax(np.abs(samples_f32)))
    half = 2048
    lo = max(0, idx - half)
    hi = min(samples_f32.size, idx + half)
    seg = samples_f32[lo:hi]
    if seg.size < 16:
        peak = float(np.max(np.abs(seg)))
        return round(20.0 * float(np.log10(max(peak, 1e-7))), 3)
    spec = np.fft.rfft(seg)
    pad = np.zeros(spec.size * 4, dtype=np.complex128)
    pad[: spec.size] = spec
    up = np.fft.irfft(pad, n=seg.size * 4) * 4.0
    tp = float(np.max(np.abs(up)))
    return round(20.0 * float(np.log10(max(tp, 1e-7))), 3)


def analyze_wav_v2(wav_path: Path, text: str) -> dict[str, Any]:
    raw_file = wav_path.read_bytes()
    sha256 = hashlib.sha256(raw_file).hexdigest()[:16]
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate() or 16000
        ch = wf.getnchannels() or 1
        pcm_raw = wf.readframes(wf.getnframes())

    s_i16 = np.frombuffer(pcm_raw[: len(pcm_raw) - (len(pcm_raw) % 2)], dtype=np.int16)
    if ch > 1 and s_i16.size >= ch:
        s_i16 = s_i16.reshape(-1, ch)[:, 0]
    if s_i16.size == 0:
        return {"audio_ok": False, "sha256": sha256}

    s = s_i16.astype(np.float32) / 32768.0
    total_samples = int(s_i16.size)
    total_dur_s = total_samples / sr

    abs_i16 = np.abs(s_i16.astype(np.int32))
    sample_peak_dbfs = round(20.0 * float(np.log10(max(float(np.max(abs_i16)) / 32768.0, 1e-7))), 3)
    true_peak_dbfs = _estimate_true_peak_dbfs(s)
    rms = float(np.sqrt(np.mean(s * s)))
    rms_dbfs = round(20.0 * float(np.log10(max(rms, 1e-7))), 3)

    at_fs = abs_i16 >= 32767
    fs_count = int(np.sum(at_fs))
    longest_run = 0
    cur = 0
    for f in at_fs:
        if f:
            cur += 1
            if cur > longest_run:
                longest_run = cur
        else:
            cur = 0

    # 20ms VAD windows (-40 dBFS threshold)
    win = max(1, int(sr * 0.02))
    n_win = total_samples // win
    thresh = 10.0 ** (-40.0 / 20.0)
    if n_win > 0:
        w_rms = np.sqrt(np.mean(s[: n_win * win].reshape(n_win, win) ** 2, axis=1))
        active_idx = np.where(w_rms > thresh)[0]
        if active_idx.size > 0:
            active_speech_s = round(float(active_idx.size) * 0.02, 3)
            span_s = round(float(active_idx[-1] - active_idx[0] + 1) * 0.02, 3)
            internal_pause_ms = int(round(max(0.0, span_s - active_speech_s) * 1000))
        else:
            active_speech_s, internal_pause_ms = 0.0, 0
    else:
        active_speech_s, internal_pause_ms = round(total_dur_s, 3), 0

    word_count = len([w for w in text.replace("<", " ").replace(">", " ").split() if w.strip()])
    wpm = round(word_count / max(active_speech_s / 60.0, 1e-4), 1) if active_speech_s > 0 else 0.0

    audio_qa_pass = (longest_run < 3) and (active_speech_s > 0.1)
    return {
        "audio_ok": True,
        "audio_qa_pass": audio_qa_pass,
        "sha256": sha256,
        "sample_rate": sr,
        "channels": ch,
        "total_duration_s": round(total_dur_s, 3),
        "active_speech_s": active_speech_s,
        "internal_pause_ms": internal_pause_ms,
        "wpm": wpm,
        "sample_peak_dbfs": sample_peak_dbfs,
        "true_peak_dbfs": true_peak_dbfs,
        "rms_dbfs": rms_dbfs,
        "full_scale_samples": fs_count,
        "longest_consecutive_clip": longest_run,
    }


def _tts_call(
    pid: str,
    group: str,
    text: str,
    lang: str = "en-IN",
    speaker: str = "aparna_en_companion",
    pace: float = 1.0,
    temperature: float | None = None,
    enable_preprocessing: bool | None = None,
    run_stt: bool = False,
) -> dict[str, Any]:
    out_wav = OUT_DIR / f"{pid}.wav"
    model = os.getenv("SARVAM_TTS_MODEL", "").strip()
    kwargs: dict[str, Any] = {
        "text": text,
        "language_code": lang,
        "speaker": speaker,
        "pace": pace,
    }
    if model:
        kwargs["model"] = model
    if temperature is not None:
        kwargs["temperature"] = temperature
    if enable_preprocessing is not None:
        kwargs["enable_preprocessing"] = enable_preprocessing

    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()
    try:
        resp = _client().text_to_speech.convert(**kwargs)
        lat_ms = round((time.perf_counter() - t0) * 1000)
        audios = getattr(resp, "audios", None) or []
        req_id = getattr(resp, "request_id", None)
        warnings = list(getattr(resp, "warnings", None) or [])
        if not audios:
            raise ValueError("Empty audios list")
        out_wav.write_bytes(base64.b64decode(audios[0]))
        metrics = analyze_wav_v2(out_wav, text)
        transcript = ""
        if run_stt and metrics.get("total_duration_s", 0) < 29.0:
            qa = check_audio(str(out_wav), text, lang)
            transcript = str(qa.get("transcript") or "").strip()
        row = {
            "id": pid,
            "group": group,
            "lang": lang,
            "speaker": speaker,
            "pace": pace,
            "temperature": temperature,
            "enable_preprocessing": enable_preprocessing,
            "timestamp_utc": ts,
            "api_ok": True,
            "request_id": req_id,
            "warnings": warnings,
            "latency_ms": lat_ms,
            "transcript": transcript,
            "text": text,
            **metrics,
        }
        print(
            f"  {group:10s} | {pid:18s} | tot={row['total_duration_s']:5.2f}s act={row['active_speech_s']:5.2f}s "
            f"pau={row['internal_pause_ms']:4d}ms wpm={row['wpm']:5.1f} | spk={row['sample_peak_dbfs']:6.2f} "
            f"tp={row['true_peak_dbfs']:6.2f} run={row['longest_consecutive_clip']} | t={temperature}"
        )
        return row
    except Exception as exc:
        print(f"  ERR {pid}: {type(exc).__name__}: {exc}")
        return {
            "id": pid,
            "group": group,
            "api_ok": False,
            "audio_qa_pass": False,
            "timestamp_utc": ts,
            "error": f"{type(exc).__name__}: {exc}",
        }


def main() -> None:
    t0 = time.perf_counter()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []

    print("\n=== Research A: Speech-Duration Variability (S01-S05 x 5 + S01 temp=0.0 x 5) ===")
    s_cases = [
        ("S01", "The train arrives at platform four at seven in the evening."),
        ("S02", "Today is a beautiful day, and I am happy to be here."),
        ("S03", "Artificial intelligence is transforming modern technology."),
        ("S04", "I thought about everything you said yesterday."),
        ("S05", "Welcome back. Today we are going to explore something fascinating."),
    ]
    for sid, txt in s_cases:
        for k in range(1, 6):
            rows.append(_tts_call(f"{sid}_def_{k}", "res_a_def", txt))
    for k in range(1, 6):
        rows.append(_tts_call(f"S01_t0_{k}", "res_a_t0", s_cases[0][1], temperature=0.0))

    print("\n=== Research B: Emotion x Speed Interference (ES01-ES05 x 3) ===")
    base = "Everything is going to change from this moment onward."
    es_cases = [
        ("ES01_calm_slow", base, 0.7),
        ("ES02_calm_fast", base, 1.5),
        ("ES03_angr_slow", f"<angry> {base}", 0.7),
        ("ES04_angr_fast", f"<angry> {base}", 1.5),
        ("ES05_happ_slow", f"<happy> {base}", 0.7),
    ]
    for eid, txt, pace in es_cases:
        for k in range(1, 4):
            rows.append(_tts_call(f"{eid}_{k}", "res_b", txt, pace=pace))

    print("\n=== Research C: Text Normalization (Symbolic vs Expanded + preprocess=False) ===")
    norm_cases = [
        ("T01_sym", "The meeting starts at 09:05 UTC.", None),
        ("T01_exp", "The meeting starts at nine oh five U T C.", None),
        ("T02_sym", "The binary representation is 10110101.", None),
        ("T02_exp", "The binary representation is one zero one one zero one zero one.", None),
        ("T03_sym", "The hexadecimal code is 0xFF00AA.", None),
        ("T03_exp", "The hexadecimal code is zero x F F zero zero A A.", None),
        ("T04_sym_pp1", "Visit example.com/api/v2/status.", True),
        ("T04_sym_pp0", "Visit example.com/api/v2/status.", False),
        ("T04_exp", "Visit example dot com slash A P I slash V two slash status.", None),
        ("T05_sym", "The IP address is 192.168.1.100.", None),
        ("T05_exp", "The IP address is one nine two dot one six eight dot one dot one zero zero.", None),
    ]
    for nid, txt, pp in norm_cases:
        rows.append(_tts_call(nid, "res_c", txt, enable_preprocessing=pp, run_stt=True))

    print("\n=== Research D: Multilingual Telugu Phonetic Consistency (M01-M05) ===")
    te_cases = [
        ("M01_roman", "Nenu intiki vellali."),
        ("M02_native", "నేను ఇంటికి వెళ్లాలి."),
        ("M03_mixed", "Nenu ఇంటికి vellali."),
        ("M04_repu_rom", "Repu morning meeting undi."),
        ("M05_repu_nat", "రేపు మార్నింగ్ మీటింగ్ ఉంది."),
    ]
    for mid, txt in te_cases:
        rows.append(_tts_call(mid, "res_d", txt, lang="te-IN", speaker="kavitha_te_narration", run_stt=True))

    # Aggregate Research A stats
    def _stats(subset: list[dict[str, Any]]) -> dict[str, Any]:
        ok = [r for r in subset if r.get("api_ok")]
        if not ok:
            return {}
        tot = [r["total_duration_s"] for r in ok]
        act = [r["active_speech_s"] for r in ok]
        wpm = [r["wpm"] for r in ok]
        rms = [r["rms_dbfs"] for r in ok]
        pau = [r["internal_pause_ms"] for r in ok]
        return {
            "n": len(ok),
            "tot_mean": round(float(np.mean(tot)), 3),
            "tot_std": round(float(np.std(tot)), 3),
            "tot_spread": round(max(tot) - min(tot), 3),
            "act_spread": round(max(act) - min(act), 3),
            "wpm_mean": round(float(np.mean(wpm)), 1),
            "wpm_spread": round(max(wpm) - min(wpm), 1),
            "pause_spread_ms": max(pau) - min(pau),
            "rms_spread_db": round(max(rms) - min(rms), 2),
        }

    summary_a = {
        sid: _stats([r for r in rows if r["id"].startswith(f"{sid}_def_")])
        for sid, _ in s_cases
    }
    summary_a["S01_temp0"] = _stats([r for r in rows if r["id"].startswith("S01_t0_")])

    summary_b = {
        eid: _stats([r for r in rows if r["id"].startswith(f"{eid}_")])
        for eid, _, _ in es_cases
    }

    overall = {
        "total_calls": len(rows),
        "api_ok": sum(1 for r in rows if r.get("api_ok")),
        "audio_qa_pass": sum(1 for r in rows if r.get("audio_qa_pass")),
        "true_clip_run_ge3": sum(1 for r in rows if r.get("longest_consecutive_clip", 0) >= 3),
        "elapsed_s": round(time.perf_counter() - t0, 1),
    }

    RESULTS_JSON.write_text(
        json.dumps({"overall": overall, "summary_a": summary_a, "summary_b": summary_b, "rows": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    lines = [
        "## 11. Round 5 Controlled Engineering Experiments (`benchmarks/round5_controlled.py`)",
        "",
        f"- **Total calls:** `{overall['total_calls']}` | **API OK:** `{overall['api_ok']}` | **Audio QA Pass:** `{overall['audio_qa_pass']}` | **True Clipping (`run >= 3`):** `{overall['true_clip_run_ge3']}`",
        "",
        "### A. Speech-Duration Variability (Default vs `temperature=0.0`)",
        "| Set | n | Mean Dur (s) | Std (s) | Total Spread (s) | Active Speech Spread (s) | Pause Spread (ms) | Mean WPM | WPM Spread | RMS Spread (dB) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for k, v in summary_a.items():
        if v:
            lines.append(f"| `{k}` | {v['n']} | {v['tot_mean']} | {v['tot_std']} | {v['tot_spread']} | {v['act_spread']} | {v['pause_spread_ms']} | {v['wpm_mean']} | {v['wpm_spread']} | {v['rms_spread_db']} |")

    lines += [
        "",
        "### B. Emotion × Speed Interference (`n=3` per condition)",
        "| Condition | n | Mean Dur (s) | Std (s) | Spread (s) | Mean WPM | RMS Spread (dB) |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for k, v in summary_b.items():
        if v:
            lines.append(f"| `{k}` | {v['n']} | {v['tot_mean']} | {v['tot_std']} | {v['tot_spread']} | {v['wpm_mean']} | {v['rms_spread_db']} |")

    lines += [
        "",
        "### C. Text Normalization (Symbolic vs Expanded & `enable_preprocessing`)",
        "| ID | `preprocess` | Total (s) | Active (s) | Sample Peak | True Peak | Transcript | `request_id` |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        if r.get("group") == "res_c" and r.get("api_ok"):
            tr = (r.get("transcript") or "").replace("|", "\\|").replace("\n", " ")[:60]
            lines.append(f"| `{r['id']}` | `{r['enable_preprocessing']}` | {r['total_duration_s']} | {r['active_speech_s']} | {r['sample_peak_dbfs']} | {r['true_peak_dbfs']} | {tr} | `{r['request_id']}` |")

    lines += [
        "",
        "### D. Multilingual Telugu Phonetic Consistency",
        "| ID | Total (s) | Active (s) | RMS (dBFS) | Sample Peak | True Peak | Transcript | `request_id` |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        if r.get("group") == "res_d" and r.get("api_ok"):
            tr = (r.get("transcript") or "").replace("|", "\\|").replace("\n", " ")[:60]
            lines.append(f"| `{r['id']}` | {r['total_duration_s']} | {r['active_speech_s']} | {r['rms_dbfs']} | {r['sample_peak_dbfs']} | {r['true_peak_dbfs']} | {tr} | `{r['request_id']}` |")

    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nDONE in {overall['elapsed_s']}s -> {REPORT_MD}")


if __name__ == "__main__":
    main()

