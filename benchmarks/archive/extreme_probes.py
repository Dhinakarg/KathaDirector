"""Round 2 Extreme Beta-Tester Harness for KathaDirector (DO NOT commit until reviewed).

Tests 4 new dimensions across the expanded 9-product Sarvam stack:
  A. Cross-Model Director Shootout: sarvam-105b vs Token Factory (gemma4, glm5.3-flash)
  B. Sarvam Prism (System-1) Accuracy Benchmark: 8-emotion classification + 6 QA verdicts
  C. TTS Extreme Stress Probes:
       - Underrepresented Indic scripts (ml-IN, od-IN, bn-IN, gu-IN) with tags
       - Indian formatting/normalization gauntlet (₹, dates, phones, abbreviations)
       - Extreme prosody corners (pace/pitch/loudness min vs default vs max)
       - Code-switch whip-saw (EN <-> HI mid-sentence)
  D. Voice Agent (Samvaad) Telephony Audio Forensic (noise floor & RMS)

Outputs:
  benchmarks/extreme_results.json
  benchmarks/EXTREME_PROBE_REPORT.md
  benchmarks/audio_samples/extreme/*.wav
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

from audio_metrics import analyze_wav
from director import direct_script
from prism_judge import judge_tts_take, suggest_emotion_tag
from qa_checker import check_audio, compute_wer_cer
from tts_client import synthesize_clip

OUT_DIR = PROJECT_ROOT / "benchmarks" / "audio_samples" / "extreme"
RESULTS_JSON = PROJECT_ROOT / "benchmarks" / "extreme_results.json"
REPORT_MD = PROJECT_ROOT / "benchmarks" / "EXTREME_PROBE_REPORT.md"


def run_suite_a_director_shootout() -> list[dict[str, Any]]:
    print("\n=== Suite A: Cross-Model Director Shootout ===")
    prompts = [
        ("hi_suspense", "hi-IN", "Audio Drama", "रात के 2 बजे पुराने रेलवे स्टेशन पर किसी के कदमों की आवाज़ सुनाई देती है।"),
        ("hinglish_ad", "hi-IN", "Radio Ad", "Diwali flash sale ad for wireless earbuds at ₹999, upbeat and urgent."),
        ("ta_narration", "ta-IN", "Story Narration", "ஒரு சிறிய கடற்கரை கிராமத்தில் விடியற்காலை மீனவர்கள் கடலுக்குச் செல்கிறார்கள்."),
    ]
    models = ["sarvam-105b", "gemma4", "glm5.3-flash"]
    rows: list[dict[str, Any]] = []
    for pid, lang, style, idea in prompts:
        for model in models:
            res = direct_script(idea=idea, language_code=lang, style=style, model=model)
            scenes = res.get("scenes") or []
            row = {
                "prompt_id": pid,
                "language_code": lang,
                "model": model,
                "ok": not res.get("used_fallback"),
                "used_fallback": bool(res.get("used_fallback")),
                "scene_count": len(scenes),
                "latency_ms": res.get("latency_ms", 0),
                "sample_text": (scenes[0]["text"][:140] if scenes else ""),
                "error": res.get("error"),
            }
            print(f"  {pid} | {model:13s} | ok={row['ok']} | scenes={row['scene_count']} | {row['latency_ms']}ms")
            rows.append(row)
    return rows


def run_suite_b_prism_benchmark() -> dict[str, Any]:
    print("\n=== Suite B: Sarvam Prism (System-1) Accuracy Benchmark ===")
    emotion_cases = [
        ("happy", "We finally won the championship! I can't stop smiling today!"),
        ("sad", "She packed her last suitcase and quietly closed the door behind her forever."),
        ("angry", "Stop lying to my face and give me back the money you stole right now!"),
        ("fear", "Wait... did you hear that scratching sound right outside the locked window?"),
        ("confused", "Wait, why are there two completely different addresses printed on this ticket?"),
        ("lust", "Come closer and stay with me tonight, I don't want this moment to end."),
        ("whisper", "Don't make a single sound, keep your voice down—he's right in the hallway."),
        ("shout", "HEY! Watch out for that truck coming around the corner—RUN!"),
    ]
    emo_rows = []
    emo_correct = 0
    for expected, line in emotion_cases:
        res = suggest_emotion_tag(line)
        pred = res.get("emotion", "")
        ok = pred == expected
        if ok:
            emo_correct += 1
        row = {
            "expected": expected,
            "predicted": pred,
            "correct": ok,
            "confidence": res.get("confidence", 0.0),
            "intensity": res.get("intensity", 0.0),
            "input_tokens": res.get("input_tokens", 0),
            "output_tokens": res.get("output_tokens", 0),
            "latency_ms": res.get("latency_ms", 0),
        }
        print(f"  EMO {expected:8s} -> {pred:8s} ({'OK' if ok else 'MISS'}) conf={row['confidence']} inten={row['intensity']} {row['latency_ms']}ms")
        emo_rows.append(row)

    qa_cases = [
        ("clean_pass", "PASS", "<happy> Welcome home, dinner is ready on the table.", "Welcome home, dinner is ready on the table."),
        ("yawn_leak", "TAG_LEAK", "[YAWN] Hello, how are you doing today?", "You're on. Hello, how are you doing today?"),
        ("closing_tag_hi", "TAG_LEAK", "[/LAUGH] यह कहानी बहुत दिलचस्प है।", "बाय। यह कहानी बहुत दिलचस्प है।"),
        ("xss_smuggle", "TAG_LEAK", "<script>alert(1)</script> Hello there.", "less than script, greater than alert one, less than by script, greater than hello there."),
        ("hi_normalize", "NORMALIZED", "आपका order कल सुबह 9 बजे delivery होगा।", "आपका ऑर्डर कल सुबह नौ बजे डिलीवरी होगा।"),
        ("dropped_clause", "CONTENT_ERROR", "Meet me at gate four before sunset with the blue folder.", "Meet me."),
    ]
    qa_rows = []
    qa_correct = 0
    for cid, expected, script, transcript in qa_cases:
        res = judge_tts_take(script, transcript)
        pred = res.get("verdict", "")
        ok = pred == expected
        if ok:
            qa_correct += 1
        row = {
            "case_id": cid,
            "expected": expected,
            "predicted": pred,
            "correct": ok,
            "confidence": res.get("confidence", 0.0),
            "input_tokens": res.get("input_tokens", 0),
            "output_tokens": res.get("output_tokens", 0),
            "latency_ms": res.get("latency_ms", 0),
        }
        print(f"  QA  {cid:14s} -> {pred:13s} ({'OK' if ok else 'MISS'}) conf={row['confidence']} {row['latency_ms']}ms")
        qa_rows.append(row)

    return {
        "emotion_accuracy": round(emo_correct / len(emotion_cases), 3),
        "qa_accuracy": round(qa_correct / len(qa_cases), 3),
        "emotion_rows": emo_rows,
        "qa_rows": qa_rows,
    }


def _wav_peak_dbfs(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    s = np.frombuffer(raw[: len(raw) - (len(raw) % 2)], dtype=np.int16).astype(np.float32) / 32768.0
    if s.size == 0:
        return -100.0
    peak = float(np.max(np.abs(s)))
    return round(20.0 * float(np.log10(max(peak, 1e-7))), 2)


def run_suite_c_tts_extremes() -> list[dict[str, Any]]:
    print("\n=== Suite C: TTS Extreme Stress Probes ===")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    probes = [
        # Underrepresented Indic scripts with tags
        ("indic_ml_tag", "ml-IN", "gokul_ta_narration", 1.0, 0.0, 1.0, "<happy> നമസ്കാരം, ഇന്ന് ഒരു മനോഹരമായ ദിവസമാണ്! [LAUGH]"),
        ("indic_od_tag", "od-IN", "roopa_hi_companion", 1.0, 0.0, 1.0, "<sad> ନମସ୍କାର, ମୁଁ ଆଜି ଟିକେ ଦୁଃଖିତ ଅଛି। [SIGH]"),
        ("indic_bn_mixed", "bn-IN", "bimal_bn_suspense", 1.0, 0.0, 1.0, "<whisper> চুপ করে শোনো, দরজার বাইরে কেউ দাঁড়িয়ে আছে। [SIGH]"),
        ("indic_gu_mixed", "gu-IN", "pooja_gu_conversational", 1.0, 0.0, 1.0, "<happy> અરે વાહ! આ સમાચાર સાંભળીને ખૂબ આનંદ થયો. [LAUGH]"),
        # Indian formatting / normalization gauntlet
        ("norm_en_gauntlet", "en-IN", "aparna_en_companion", 1.0, 0.0, 1.0, "Dr. Iyer confirmed ₹1,25,000 GST (18%) due on 28/12/2026 at 14:30 IST. Call 98765-43210."),
        ("norm_hi_gauntlet", "hi-IN", "roopa_hi_companion", 1.0, 0.0, 1.0, "डॉ. शर्मा ने कहा कि ₹1,25,000 का बिल 28/12/2026 को 14:30 बजे तक जमा करें।"),
        # Code-switch whip-saw
        ("codeswitch_whipsaw", "hi-IN", "shubh_enhi_companion", 1.0, 0.0, 1.0, "<happy> Actually यार, the meeting got postponed तो let's grab chai at 5 PM, okay?"),
        # Prosody extreme corners
        ("prosody_min_corner", "en-IN", "aparna_en_companion", 0.5, -0.5, 0.5, "Testing minimum pace, pitch, and loudness settings right now."),
        ("prosody_default", "en-IN", "aparna_en_companion", 1.0, 0.0, 1.0, "Testing minimum pace, pitch, and loudness settings right now."),
        ("prosody_max_corner", "en-IN", "aparna_en_companion", 2.0, 0.5, 2.0, "Testing minimum pace, pitch, and loudness settings right now."),
    ]
    rows: list[dict[str, Any]] = []
    for pid, lang, speaker, pace, pitch, loud, text in probes:
        out_wav = OUT_DIR / f"{pid}.wav"
        tts = synthesize_clip(
            text=text,
            language_code=lang,
            speaker=speaker,
            pace=pace,
            pitch=pitch,
            loudness=loud,
            out_path=str(out_wav),
        )
        ac = analyze_wav(out_wav, char_count=len(text)) if tts.get("ok") else {"ok": False}
        qa = check_audio(str(out_wav), text, lang) if tts.get("ok") else {"ok": False}
        wer = compute_wer_cer(text, str(qa.get("transcript") or "")) if qa.get("ok") else {}
        peak_db = _wav_peak_dbfs(out_wav) if tts.get("ok") and out_wav.exists() else None
        dur = float(ac.get("duration_s", 0.0)) if ac.get("ok") else 0.0
        rtf = round((float(tts.get("latency_ms", 0)) / 1000.0) / dur, 3) if dur > 0 else None
        row = {
            "id": pid,
            "language_code": lang,
            "speaker": speaker,
            "pace": pace,
            "pitch": pitch,
            "loudness": loud,
            "ok": bool(tts.get("ok")),
            "request_id": tts.get("request_id"),
            "warnings": tts.get("warnings") or [],
            "latency_ms": tts.get("latency_ms"),
            "duration_s": dur,
            "rtf": rtf,
            "rms_dbfs": ac.get("rms_dbfs"),
            "peak_dbfs": peak_db,
            "clipping": (peak_db is not None and peak_db >= -0.1),
            "drift_db": ac.get("energy_drift_db"),
            "wer": wer.get("wer"),
            "cer": wer.get("cer"),
            "transcript": qa.get("transcript"),
            "error": tts.get("error") or qa.get("error"),
        }
        print(f"  {pid:20s} | ok={row['ok']} | {dur:5.2f}s | rtf={rtf} | peak={peak_db}dB | wer={row['wer']} | warn={len(row['warnings'])}")
        rows.append(row)
    return rows


def run_suite_d_voice_agent_forensic() -> dict[str, Any]:
    print("\n=== Suite D: Voice Agent Telephony Audio Forensic ===")
    tmp_dir = PROJECT_ROOT / "tmp_audio"
    wavs = sorted(tmp_dir.glob("voice_agent_*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not wavs:
        return {"ok": False, "note": "No local voice_agent_*.wav found in tmp_audio/"}
    latest = wavs[0]
    with wave.open(str(latest), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    s = np.frombuffer(raw[: len(raw) - (len(raw) % 2)], dtype=np.int16).astype(np.float32) / 32768.0
    frame_len = max(1, int(sr * 0.05))  # 50ms frames
    frames = [s[i : i + frame_len] for i in range(0, len(s) - frame_len, frame_len)]
    rms_list = [float(np.sqrt(np.mean(f * f))) for f in frames]
    db_list = [20.0 * float(np.log10(max(r, 1e-7))) for r in rms_list]
    noise_floor = round(float(np.percentile(db_list, 10)), 2) if db_list else -100.0
    speech_p90 = round(float(np.percentile(db_list, 90)), 2) if db_list else -100.0
    overall_rms = round(20.0 * float(np.log10(max(float(np.sqrt(np.mean(s * s))), 1e-7))), 2)
    snr_est = round(speech_p90 - noise_floor, 2)
    info = {
        "ok": True,
        "file": latest.name,
        "sample_rate": sr,
        "channels": ch,
        "sample_width_bytes": sw,
        "duration_s": round(len(s) / max(sr, 1), 2),
        "overall_rms_dbfs": overall_rms,
        "noise_floor_p10_dbfs": noise_floor,
        "speech_p90_dbfs": speech_p90,
        "estimated_snr_db": snr_est,
        "peak_dbfs": _wav_peak_dbfs(latest),
    }
    print(f"  {latest.name}: sr={sr}Hz dur={info['duration_s']}s rms={overall_rms}dBFS floor_p10={noise_floor}dBFS speech_p90={speech_p90}dBFS SNR={snr_est}dB")
    return info


def write_markdown(data: dict[str, Any]) -> None:
    lines = [
        "## 8. Round 2 Extreme Beta-Tester Suite (`benchmarks/extreme_probes.py`)",
        "",
        "### A. Cross-Model Director Shootout (`sarvam-105b` vs Token Factory)",
        "| Prompt | Model | OK | Scenes | Latency (ms) | Sample Output |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in data["suite_a_director"]:
        sample = (r["sample_text"] or r["error"] or "").replace("|", "\\|").replace("\n", " ")
        lines.append(f"| `{r['prompt_id']}` | `{r['model']}` | {r['ok']} | {r['scene_count']} | {r['latency_ms']} | {sample} |")

    b = data["suite_b_prism"]
    lines += [
        "",
        f"### B. Sarvam Prism (`sarvam-prism`, `output_tokens=0`) Accuracy Benchmark",
        f"- **8-Emotion Tag Accuracy:** `{b['emotion_accuracy']:.1%}`",
        f"- **6-Case QA Verdict Accuracy:** `{b['qa_accuracy']:.1%}`",
        "",
        "| Expected | Predicted | Match | Confidence | Intensity (0–3) | Latency (ms) | Tokens (in/out) |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in b["emotion_rows"]:
        lines.append(
            f"| `<{r['expected']}>` | `<{r['predicted']}>` | {'YES' if r['correct'] else 'NO'} | {r['confidence']} | {r['intensity']} | {r['latency_ms']} | {r['input_tokens']}/{r['output_tokens']} |"
        )
    lines += [
        "",
        "| Case | Expected Verdict | Predicted | Match | Confidence | Latency (ms) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in b["qa_rows"]:
        lines.append(
            f"| `{r['case_id']}` | `{r['expected']}` | `{r['predicted']}` | {'YES' if r['correct'] else 'NO'} | {r['confidence']} | {r['latency_ms']} |"
        )

    lines += [
        "",
        "### C. TTS Extreme Stress Probes (Underrepresented Indic, Normalization, Code-Switch & Prosody Corners)",
        "| ID | Lang | Dur (s) | RTF | RMS (dBFS) | Peak (dBFS) | Clipping | WER | Warnings | `request_id` |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in data["suite_c_tts"]:
        warns = "; ".join(str(w) for w in r["warnings"]) if r["warnings"] else "none"
        lines.append(
            f"| `{r['id']}` | `{r['language_code']}` | {r['duration_s']} | {r['rtf']} | {r['rms_dbfs']} | {r['peak_dbfs']} | {'YES' if r['clipping'] else 'NO'} | {r['wer']} | {warns} | `{r['request_id']}` |"
        )

    d = data["suite_d_voice_agent"]
    lines += [
        "",
        "### D. Voice Agent (Samvaad) Telephony Audio Forensic",
    ]
    if d.get("ok"):
        lines += [
            f"- **Sample:** `{d['file']}` (`{d['sample_rate']} Hz`, `{d['duration_s']}s`, mono 16-bit PCM)",
            f"- **Overall RMS:** `{d['overall_rms_dbfs']} dBFS` | **Peak:** `{d['peak_dbfs']} dBFS`",
            f"- **Noise Floor (p10):** `{d['noise_floor_p10_dbfs']} dBFS` | **Speech (p90):** `{d['speech_p90_dbfs']} dBFS` | **Est. SNR:** `{d['estimated_snr_db']} dB`",
        ]
    else:
        lines.append(f"- _{d.get('note', 'not available')}_")

    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    t0 = time.perf_counter()
    data = {
        "suite_a_director": run_suite_a_director_shootout(),
        "suite_b_prism": run_suite_b_prism_benchmark(),
        "suite_c_tts": run_suite_c_tts_extremes(),
        "suite_d_voice_agent": run_suite_d_voice_agent_forensic(),
        "total_elapsed_s": round(time.perf_counter() - t0, 1),
    }
    RESULTS_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    write_markdown(data)
    print(f"\nDONE in {data['total_elapsed_s']}s -> {REPORT_MD}")


if __name__ == "__main__":
    main()

