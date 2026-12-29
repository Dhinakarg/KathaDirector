"""Round 4 Engineering Forensics Suite (DO NOT commit until user asks).

Directly investigates the 5 critical audit questions raised after Round 3:
  A. Clipping Waveform Forensic: distinguishes harmless 0 dBFS peak normalization
     from TRUE flat-topped clipping (consecutive full-scale sample runs, clipping
     ratio %, crest factor, leading/trailing silence).
  B. Repeatability Forensic (n=10 identical takes): compares TOTAL duration vs
     TRIMMED SPEECH duration (excluding silence) to isolate prosody variance
     from padding silence.
  C. Telugu 3-Script Representation Study (ML01 Romanized, ML02 Native, ML03 Mixed).
  D. URL Pronunciation Isolation (spoken form vs raw URL).
  E. Style x Speed Independence (<happy>/<angry> x pace 0.7 / 1.5).
  F. Technical Normalization (₹ range, filename, IP, hex, binary, IST/UTC).

Outputs:
  benchmarks/round4_results.json
  benchmarks/ROUND4_FORENSICS_REPORT.md
  benchmarks/audio_samples/round4/*.wav
"""

from __future__ import annotations

import json
import sys
import time
import wave
from pathlib import Path
from typing import Any

import numpy as np
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
load_dotenv(PROJECT_ROOT / ".env")

from qa_checker import check_audio
from tts_client import synthesize_clip

OUT_DIR = PROJECT_ROOT / "benchmarks" / "audio_samples" / "round4"
RESULTS_JSON = PROJECT_ROOT / "benchmarks" / "round4_results.json"
REPORT_MD = PROJECT_ROOT / "benchmarks" / "ROUND4_FORENSICS_REPORT.md"


def analyze_waveform_forensic(wav_path: Path, silence_thresh_db: float = -40.0) -> dict[str, Any]:
    """Detailed waveform integrity metrics for 16-bit mono WAV."""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate() or 16000
        ch = wf.getnchannels() or 1
        raw = wf.readframes(wf.getnframes())

    s_i16 = np.frombuffer(raw[: len(raw) - (len(raw) % 2)], dtype=np.int16)
    if ch > 1 and s_i16.size >= ch:
        s_i16 = s_i16.reshape(-1, ch)[:, 0]
    if s_i16.size == 0:
        return {"ok": False}

    s = s_i16.astype(np.float32) / 32768.0
    total_samples = int(s_i16.size)
    total_dur_s = total_samples / sr

    abs_i16 = np.abs(s_i16.astype(np.int32))
    sample_peak_abs = float(np.max(abs_i16)) / 32768.0
    sample_peak_dbfs = round(20.0 * float(np.log10(max(sample_peak_abs, 1e-7))), 3)

    rms = float(np.sqrt(np.mean(s * s)))
    rms_dbfs = round(20.0 * float(np.log10(max(rms, 1e-7))), 3)
    crest_db = round(sample_peak_dbfs - rms_dbfs, 2)

    # Full-scale saturation check (>= 32767 or <= -32768)
    at_fs = abs_i16 >= 32767
    fs_count = int(np.sum(at_fs))
    clip_ratio_pct = round(100.0 * fs_count / total_samples, 5)

    # Longest consecutive full-scale run
    longest_run = 0
    cur_run = 0
    for flag in at_fs:
        if flag:
            cur_run += 1
            if cur_run > longest_run:
                longest_run = cur_run
        else:
            cur_run = 0

    # Leading / trailing silence & trimmed speech duration (20ms windows)
    win = max(1, int(sr * 0.02))
    thresh_amp = 10.0 ** (silence_thresh_db / 20.0)
    n_win = total_samples // win
    if n_win > 0:
        w_rms = np.sqrt(np.mean(s[: n_win * win].reshape(n_win, win) ** 2, axis=1))
        active = np.where(w_rms > thresh_amp)[0]
        if active.size > 0:
            lead_ms = int(active[0] * 20)
            trail_ms = int((n_win - 1 - active[-1]) * 20)
            trimmed_s = round((int(active[-1]) - int(active[0]) + 1) * 0.02, 3)
        else:
            lead_ms, trail_ms, trimmed_s = int(total_dur_s * 1000), 0, 0.0
    else:
        lead_ms, trail_ms, trimmed_s = 0, 0, round(total_dur_s, 3)

    return {
        "ok": True,
        "sample_rate": sr,
        "total_duration_s": round(total_dur_s, 3),
        "trimmed_speech_s": trimmed_s,
        "leading_silence_ms": lead_ms,
        "trailing_silence_ms": trail_ms,
        "sample_peak_dbfs": sample_peak_dbfs,
        "rms_dbfs": rms_dbfs,
        "crest_factor_db": crest_db,
        "full_scale_samples": fs_count,
        "clip_ratio_pct": clip_ratio_pct,
        "longest_consecutive_clip": longest_run,
        "true_clip_suspected": longest_run >= 3,
    }


def _run(
    pid: str,
    group: str,
    text: str,
    lang: str = "en-IN",
    speaker: str = "aparna_en_companion",
    pace: float = 1.0,
    run_stt: bool = False,
) -> dict[str, Any]:
    out_wav = OUT_DIR / f"{pid}.wav"
    tts = synthesize_clip(
        text=text,
        language_code=lang,
        speaker=speaker,
        pace=pace,
        out_path=str(out_wav),
    )
    wf = analyze_waveform_forensic(out_wav) if tts.get("ok") and out_wav.exists() else {"ok": False}
    transcript = ""
    if run_stt and tts.get("ok") and wf.get("total_duration_s", 0) < 29.0:
        qa = check_audio(str(out_wav), text, lang)
        transcript = str(qa.get("transcript") or "").strip()
    row = {
        "id": pid,
        "group": group,
        "lang": lang,
        "pace": pace,
        "text": text,
        "ok": bool(tts.get("ok")),
        "request_id": tts.get("request_id"),
        "warnings": tts.get("warnings") or [],
        "latency_ms": tts.get("latency_ms"),
        "transcript": transcript,
        **wf,
    }
    print(
        f"  {group:12s} | {pid:18s} | tot={wf.get('total_duration_s')}s trim={wf.get('trimmed_speech_s')}s "
        f"| peak={wf.get('sample_peak_dbfs')}dB fs={wf.get('full_scale_samples')} run={wf.get('longest_consecutive_clip')} "
        f"| lead/tr={wf.get('leading_silence_ms')}/{wf.get('trailing_silence_ms')}ms"
    )
    return row


def main() -> None:
    t0 = time.perf_counter()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []

    print("\n=== A & B: Repeatability + Clipping Forensic (n=10 identical takes) ===")
    rpt_text = "The train arrives at platform four at seven in the evening."
    rpt_rows = []
    for k in range(1, 11):
        r = _run(f"RPT_{k:02d}", "repeat_10x", rpt_text, run_stt=(k in (1, 10)))
        rpt_rows.append(r)
        rows.append(r)

    print("\n=== A2: High-Energy vs Soft vs Short Clipping Checks ===")
    for pid, txt in [
        ("A02_stop_shout", "<shout> STOP! STOP! STOP!"),
        ("A03_soft_whisper", "<whisper> Please speak very softly."),
        ("A04_not_accept", "<angry> I AM NOT GOING TO ACCEPT THIS!"),
        ("A05_short_hello", "Hello."),
    ]:
        rows.append(_run(pid, "clip_energy", txt))

    print("\n=== C: Telugu 3-Script Representation Study ===")
    for pid, txt in [
        ("ML01_te_roman", "Nenu intiki vellali."),
        ("ML02_te_native", "నేను ఇంటికి వెళ్లాలి."),
        ("ML03_te_mixed", "Nenu ఇంటికి vellali."),
    ]:
        rows.append(_run(pid, "te_3script", txt, lang="te-IN", speaker="kavitha_te_narration", run_stt=True))

    print("\n=== D: URL Pronunciation Isolation ===")
    for pid, txt in [
        ("URL_raw", "Visit https://example.com/api/v2/status."),
        ("URL_spoken", "Visit example dot com slash API slash V2 slash status."),
        ("URL_split", "The domain is example dot com, and the path is API V2 status."),
    ]:
        rows.append(_run(pid, "url_isolate", txt, run_stt=True))

    print("\n=== E: Style x Speed Independence ===")
    base = "We need to leave right now and get to the station."
    for pid, txt, pace in [
        ("IND_calm_slow", base, 0.7),
        ("IND_calm_fast", base, 1.5),
        ("IND_angr_slow", f"<angry> {base}", 0.7),
        ("IND_angr_fast", f"<angry> {base}", 1.5),
    ]:
        rows.append(_run(pid, "style_speed", txt, pace=pace))

    print("\n=== F: Technical Normalization ===")
    for pid, txt in [
        ("TN02_inr_range", "The price increased from ₹999 to ₹1,499."),
        ("TN05_filename", "The file is named report_final_v2.3.1.pdf."),
        ("TN06_ip_addr", "The IP address is 192.168.1.100."),
        ("TN07_hex", "The hexadecimal value is 0xFF00AA."),
        ("TN08_binary", "The binary number is 10110101."),
        ("TN09_timezones", "The meeting is at 09:05 IST, or 03:35 UTC."),
    ]:
        rows.append(_run(pid, "tech_norm", txt, run_stt=True))

    # Compute summary stats for the 10x repeatability group
    ok_rpt = [r for r in rpt_rows if r["ok"]]
    tot_d = [r["total_duration_s"] for r in ok_rpt]
    trm_d = [r["trimmed_speech_s"] for r in ok_rpt]
    rms_d = [r["rms_dbfs"] for r in ok_rpt]
    fs_runs = [r["longest_consecutive_clip"] for r in rows if r["ok"]]
    summary = {
        "total_probes": len(rows),
        "passed": sum(1 for r in rows if r["ok"]),
        "total_dur_spread_s": round(max(tot_d) - min(tot_d), 3) if tot_d else 0.0,
        "total_dur_mean_s": round(float(np.mean(tot_d)), 3) if tot_d else 0.0,
        "total_dur_std_s": round(float(np.std(tot_d)), 3) if tot_d else 0.0,
        "trimmed_dur_spread_s": round(max(trm_d) - min(trm_d), 3) if trm_d else 0.0,
        "trimmed_dur_mean_s": round(float(np.mean(trm_d)), 3) if trm_d else 0.0,
        "trimmed_dur_std_s": round(float(np.std(trm_d)), 3) if trm_d else 0.0,
        "rms_spread_db": round(max(rms_d) - min(rms_d), 2) if rms_d else 0.0,
        "true_clip_count_run_ge3": sum(1 for x in fs_runs if x >= 3),
        "max_consecutive_clip_run": max(fs_runs) if fs_runs else 0,
        "elapsed_s": round(time.perf_counter() - t0, 1),
    }

    payload = {"summary": summary, "rows": rows}
    RESULTS_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "## 10. Round 4 Engineering Forensics (`benchmarks/round4_forensics.py`)",
        "",
        f"- **Total probes:** `{summary['total_probes']}` | **Passed:** `{summary['passed']}` | **True clipping (`run >= 3`):** `{summary['true_clip_count_run_ge3']}` (max run: `{summary['max_consecutive_clip_run']}` samples)",
        f"- **10x Repeatability — Total duration:** mean `{summary['total_dur_mean_s']}s`, std `{summary['total_dur_std_s']}s`, spread **`{summary['total_dur_spread_s']}s`**",
        f"- **10x Repeatability — Trimmed speech (silence removed):** mean `{summary['trimmed_dur_mean_s']}s`, std `{summary['trimmed_dur_std_s']}s`, spread **`{summary['trimmed_dur_spread_s']}s`**",
        f"- **10x Repeatability — RMS spread:** **`{summary['rms_spread_db']} dB`**",
        "",
        "| Group | ID | Total (s) | Trimmed (s) | Lead/Trail (ms) | Peak (dBFS) | RMS (dBFS) | Crest (dB) | FS Samples | Max Run | Clip>=3? | Transcript | `request_id` |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        t_clean = (r.get("transcript") or "").replace("|", "\\|").replace("\n", " ")[:60]
        lines.append(
            f"| `{r['group']}` | `{r['id']}` | {r.get('total_duration_s')} | {r.get('trimmed_speech_s')} | "
            f"{r.get('leading_silence_ms')}/{r.get('trailing_silence_ms')} | {r.get('sample_peak_dbfs')} | "
            f"{r.get('rms_dbfs')} | {r.get('crest_factor_db')} | {r.get('full_scale_samples')} | "
            f"{r.get('longest_consecutive_clip')} | {'YES' if r.get('true_clip_suspected') else 'NO'} | {t_clean} | `{r.get('request_id')}` |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nDONE in {summary['elapsed_s']}s -> {REPORT_MD}")


if __name__ == "__main__":
    main()

