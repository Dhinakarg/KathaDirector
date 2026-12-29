"""Round 3 Master Checklist Priority Suite (DO NOT commit until user asks).

Covers the highest-signal gaps from the 150+ TTS Beta Testing Master Checklist:
  1. Homographs (read, wind, lead, object, tear) — contextual pronunciation
  2. Code-switching (Telugu-English L06/L10, Romanized Hindi-English L01)
  3. Structured/Math/URL/Adversarial text (N04, N11, N14, N15, X01, X02, X04, X06, X13, X14)
  4. Punctuation contrast ('Let's eat, Grandma.' vs 'Let's eat Grandma.', tomorrow ./?/!/...)
  5. Whisper-to-Shout dynamic range transition (DSP first-half vs second-half dB jump)
  6. Repeatability (5 identical takes — duration/RMS/peak variance)
  7. API robustness (whitespace-only, invalid voice ID, unsupported language)

Outputs:
  benchmarks/master_checklist_results.json
  benchmarks/MASTER_CHECKLIST_REPORT.md
  benchmarks/audio_samples/checklist/*.wav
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
from qa_checker import check_audio, compute_wer_cer
from tts_client import synthesize_clip

OUT_DIR = PROJECT_ROOT / "benchmarks" / "audio_samples" / "checklist"
RESULTS_JSON = PROJECT_ROOT / "benchmarks" / "master_checklist_results.json"
REPORT_MD = PROJECT_ROOT / "benchmarks" / "MASTER_CHECKLIST_REPORT.md"


def _peak_dbfs(path: Path) -> float | None:
    if not path.exists():
        return None
    with wave.open(str(path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    s = np.frombuffer(raw[: len(raw) - (len(raw) % 2)], dtype=np.int16).astype(np.float32) / 32768.0
    if s.size == 0:
        return -100.0
    return round(20.0 * float(np.log10(max(float(np.max(np.abs(s))), 1e-7))), 2)


def _run_probe(
    pid: str,
    group: str,
    text: str,
    lang: str = "en-IN",
    speaker: str = "aparna_en_companion",
    run_stt: bool = True,
) -> dict[str, Any]:
    out_wav = OUT_DIR / f"{pid}.wav"
    tts = synthesize_clip(
        text=text,
        language_code=lang,
        speaker=speaker,
        out_path=str(out_wav),
    )
    ok = bool(tts.get("ok"))
    ac = analyze_wav(out_wav, char_count=len(text)) if ok else {"ok": False}
    dur = float(ac.get("duration_s", 0.0)) if ac.get("ok") else 0.0
    peak = _peak_dbfs(out_wav) if ok else None
    transcript = ""
    wer_val = None
    stt_err = None
    if ok and run_stt and dur > 0 and dur < 29.0:
        qa = check_audio(str(out_wav), text, lang)
        transcript = str(qa.get("transcript") or "").strip()
        stt_err = qa.get("error")
        wer_info = compute_wer_cer(text, transcript)
        wer_val = wer_info.get("wer")
    row = {
        "id": pid,
        "group": group,
        "language_code": lang,
        "speaker": speaker,
        "text": text,
        "ok": ok,
        "request_id": tts.get("request_id"),
        "warnings": tts.get("warnings") or [],
        "latency_ms": tts.get("latency_ms"),
        "duration_s": dur,
        "rms_dbfs": ac.get("rms_dbfs"),
        "peak_dbfs": peak,
        "clipping": (peak is not None and peak >= -0.05),
        "drift_db": ac.get("energy_drift_db"),
        "transcript": transcript,
        "wer": wer_val,
        "error": tts.get("error") or stt_err,
    }
    print(f"  {group:14s} | {pid:20s} | ok={ok} | {dur:5.2f}s | rms={row['rms_dbfs']} | peak={peak} | warn={len(row['warnings'])} | {transcript[:45]}")
    return row


def main() -> None:
    t0 = time.perf_counter()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []

    print("\n=== 1. Homographs (P11-P20) ===")
    for pid, txt in [
        ("P11_read_past", "I read the book yesterday."),
        ("P12_read_pres", "I read books every day."),
        ("P13_wind_noun", "The wind is strong."),
        ("P14_wind_verb", "Please wind the clock."),
        ("P15_lead_both", "The lead actor will lead the team."),
        ("P17_object_both", "I object to that object."),
        ("P20_tear_both", "The tear rolled down as I tear the paper."),
    ]:
        rows.append(_run_probe(pid, "homograph", txt))

    print("\n=== 2. Code-Switching (L01, L06, L10) ===")
    rows.append(_run_probe("L01_hi_en_rom", "codeswitch", "Yaar, I thought the meeting was at ten.", "hi-IN", "shubh_enhi_companion"))
    rows.append(_run_probe("L06_te_en", "codeswitch", "Nenu actually meeting ki late avutunnanu.", "te-IN", "kavitha_te_narration"))
    rows.append(_run_probe("L10_te_en", "codeswitch", "Konchem wait cheyyandi, I'll be back in five minutes.", "te-IN", "kavitha_te_narration"))

    print("\n=== 3. Structured, Math, URL & Adversarial (N/X) ===")
    for pid, txt in [
        ("N04_prob", "The probability is 0.0000456."),
        ("N11_equation", "The equation is x² + y² = z²."),
        ("N14_email", "The email is test.user+beta@example.co.in."),
        ("N15_url", "Visit https://example.com/api/v2/status."),
        ("X01_punct_burst", "Wait!!! What?!?!?! Really????"),
        ("X02_elongated", "Nooooooooooooooooo!"),
        ("X04_dots_only", "..........."),
        ("X06_acronyms", "AI/ML/NLP/TTS/ASR/LLM"),
        ("X13_symbols", "The password contains symbols: @#$%^&*!"),
        ("X14_long_word", "A very long word: pneumonoultramicroscopicsilicovolcanoconiosis."),
    ]:
        rows.append(_run_probe(pid, "adversarial", txt))

    print("\n=== 4. Punctuation & Semantic Contrast ===")
    for pid, txt in [
        ("G01_eat_comma", "Let's eat, Grandma."),
        ("G02_eat_nocomma", "Let's eat Grandma."),
        ("PC01_period", "You're coming tomorrow."),
        ("PC02_question", "You're coming tomorrow?"),
        ("PC03_exclaim", "You're coming tomorrow!"),
        ("PC04_ellipsis", "You're coming tomorrow..."),
    ]:
        rows.append(_run_probe(pid, "punctuation", txt))

    print("\n=== 5. Whisper-to-Shout Dynamic Range Transition ===")
    rows.append(_run_probe("DYN_whisp_shout", "dynamic", "<whisper> Keep quiet... someone is right outside the door. <shout> RUN NOW!"))

    print("\n=== 6. Repeatability (5 Identical Takes) ===")
    rep_text = "The train arrives at platform four at seven in the evening."
    rep_rows = []
    for k in range(1, 6):
        r = _run_probe(f"REP_take_{k}", "repeatability", rep_text, run_stt=(k in (1, 5)))
        rep_rows.append(r)
        rows.append(r)
    rep_durs = [r["duration_s"] for r in rep_rows if r["ok"]]
    rep_rms = [r["rms_dbfs"] for r in rep_rows if r["ok"] and r["rms_dbfs"] is not None]

    print("\n=== 7. API Robustness (R01, R03, R04) ===")
    rob_rows = []
    for pid, txt, lang, spk in [
        ("R01_whitespace", "   ", "en-IN", "aparna_en_companion"),
        ("R03_bad_voice", "Hello world.", "en-IN", "fake_nonexistent_voice_999"),
        ("R04_bad_lang", "Hello world.", "ja-JP", "aparna_en_companion"),
    ]:
        r = _run_probe(pid, "robustness", txt, lang, spk, run_stt=False)
        rob_rows.append(r)
        rows.append(r)

    summary = {
        "total_probes": len(rows),
        "passed": sum(1 for r in rows if r["ok"]),
        "clipping_count": sum(1 for r in rows if r["clipping"]),
        "warnings_count": sum(1 for r in rows if r["warnings"]),
        "repeatability_duration_spread_s": round(max(rep_durs) - min(rep_durs), 3) if len(rep_durs) > 1 else 0.0,
        "repeatability_rms_spread_db": round(max(rep_rms) - min(rep_rms), 2) if len(rep_rms) > 1 else 0.0,
        "elapsed_s": round(time.perf_counter() - t0, 1),
    }

    payload = {"summary": summary, "rows": rows}
    RESULTS_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # Build Markdown report
    lines = [
        "## 9. Round 3 Master Checklist Priority Suite (`benchmarks/master_checklist_probes.py`)",
        "",
        f"- **Total probes:** `{summary['total_probes']}` | **Passed TTS:** `{summary['passed']}` | **Warnings:** `{summary['warnings_count']}` | **Clipping (`>= -0.05 dBFS`):** `{summary['clipping_count']}`",
        f"- **5-Take Repeatability:** duration spread **`{summary['repeatability_duration_spread_s']}s`**, RMS spread **`{summary['repeatability_rms_spread_db']} dB`**",
        "",
        "| Group | ID | OK | Dur (s) | RMS (dBFS) | Peak (dBFS) | Drift (dB) | Warnings | Transcript / Error | `request_id` |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        warns = "; ".join(str(w) for w in r["warnings"]) if r["warnings"] else "none"
        note = (r["transcript"] or r["error"] or "").replace("|", "\\|").replace("\n", " ")[:90]
        lines.append(
            f"| `{r['group']}` | `{r['id']}` | {r['ok']} | {r['duration_s']} | {r['rms_dbfs']} | {r['peak_dbfs']} | {r['drift_db']} | {warns} | {note} | `{r['request_id']}` |"
        )

    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nDONE in {summary['elapsed_s']}s -> {REPORT_MD}")


if __name__ == "__main__":
    main()

