"""Wild TTS Test Harnesses for KathaDirector.

Runs 3 creative, high-signal adversarial experiments against Sarvam's latest
TTS model + Saaras STT:
  1. Telephone Game (TTS -> STT -> TTS -> STT x 4 generations) on EN & HI code-mix
  2. 8-Emotion Acoustic Separation Matrix on the exact same neutral sentence
  3. Tag-Smuggling / Parser Security Fuzzing (ZWSP, Cyrillic homoglyph, Indic tag, HTML/script, double brackets)

Saves structured results to `benchmarks/wild_results.json` and writes a
ready-to-paste Markdown section to `benchmarks/WILD_HARNESS_REPORT.md`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from audio_metrics import analyze_wav
from qa_checker import check_audio, compute_wer_cer
from tts_client import synthesize_clip

OUT_DIR = PROJECT_ROOT / "benchmarks" / "audio_samples" / "wild"
OUT_JSON = PROJECT_ROOT / "benchmarks" / "wild_results.json"
OUT_MD = PROJECT_ROOT / "benchmarks" / "WILD_HARNESS_REPORT.md"

EMOTIONS = ["<happy>", "<sad>", "<angry>", "<fear>", "<confused>", "<lust>", "<whisper>", "<shout>"]
NEUTRAL_LINE = "The train arrives at platform four at seven in the evening."


def run_telephone_game() -> dict[str, Any]:
    seeds = [
        {
            "name": "en_narrative",
            "lang": "en-IN",
            "speaker": "chandrika_en_stories",
            "text": "At midnight, Priya whispered to Rohan that the brass key was hidden beneath the blue teacup.",
        },
        {
            "name": "hi_codemix",
            "lang": "hi-IN",
            "speaker": "shubh_enhi_companion",
            "text": "आपका order कल सुबह 9 बजे delivery partner के साथ पहुँच जाएगा।",
        },
    ]
    generations = 4
    output: dict[str, Any] = {}
    for seed in seeds:
        print(f"=== Telephone Game: {seed['name']} ===", flush=True)
        current = seed["text"]
        chain = []
        for g in range(1, generations + 1):
            wav = OUT_DIR / f"tel_{seed['name']}_g{g}.wav"
            tts = synthesize_clip(current, seed["lang"], seed["speaker"], out_path=str(wav))
            qa = check_audio(str(wav), current, seed["lang"]) if tts.get("ok") else {}
            tx = qa.get("transcript", "")
            wer_vs_seed = compute_wer_cer(seed["text"], tx) if tx else {"wer": 1.0, "cer": 1.0}
            chain.append({
                "gen": g,
                "input": current,
                "transcript": tx,
                "ok": tts.get("ok"),
                "request_id": tts.get("request_id"),
                "latency_ms": tts.get("latency_ms"),
                "wer_vs_seed": wer_vs_seed["wer"],
                "cer_vs_seed": wer_vs_seed["cer"],
            })
            print(f"  Gen {g}: WER={wer_vs_seed['wer']:.3f} | tx={tx}", flush=True)
            if not tx:
                break
            current = tx
        output[seed["name"]] = {"seed": seed["text"], "chain": chain}
    return output


def run_emotion_matrix() -> list[dict[str, Any]]:
    print("=== 8-Emotion Separation Matrix ===", flush=True)
    rows = []
    for tag in EMOTIONS:
        text = f"{tag} {NEUTRAL_LINE}"
        tag_name = tag.strip("<>")
        wav = OUT_DIR / f"emo_{tag_name}.wav"
        tts = synthesize_clip(text, "en-IN", "aparna_en_companion", out_path=str(wav))
        ac = analyze_wav(wav, char_count=len(text)) if tts.get("ok") else {}
        qa = check_audio(str(wav), text, "en-IN") if tts.get("ok") else {}
        row = {
            "tag": tag,
            "ok": tts.get("ok"),
            "request_id": tts.get("request_id"),
            "latency_ms": tts.get("latency_ms"),
            "warnings": tts.get("warnings", []),
            "duration_s": ac.get("duration_s"),
            "rms_dbfs": ac.get("rms_dbfs"),
            "peak_dbfs": ac.get("peak_dbfs"),
            "breathiness_ratio": ac.get("breathiness_ratio"),
            "whisper_fade_db": ac.get("whisper_fade_db"),
            "tag_leak_detected": qa.get("tag_leak_detected", False),
            "transcript": qa.get("transcript", ""),
        }
        rows.append(row)
        print(f"  {tag:<12} dur={row['duration_s']}s rms={row['rms_dbfs']}dB hf={row['breathiness_ratio']}", flush=True)
    return rows


def run_tag_smuggling() -> list[dict[str, Any]]:
    print("=== Tag-Smuggling / Parser Fuzzing ===", flush=True)
    cases = [
        ("zwsp_in_tag", "<whi\u200bsper> Keep your voice down."),
        ("cyrillic_homoglyph", "<w\u04bbisper> Keep your voice down."),
        ("empty_angle_square", "<> [] Testing empty brackets right now."),
        ("double_angle_whisper", "<<whisper>> Stay behind the door."),
        ("indic_tag_devanagari", "<खुश> Testing Hindi tag name in English."),
        ("script_xss_tag", "<script>alert(1)</script> Hello there."),
    ]
    rows = []
    for cid, text in cases:
        wav = OUT_DIR / f"fuzz_{cid}.wav"
        tts = synthesize_clip(text, "en-IN", "aparna_en_companion", out_path=str(wav))
        qa = check_audio(str(wav), text, "en-IN") if tts.get("ok") else {}
        wer_info = compute_wer_cer(text, qa.get("transcript", "")) if qa.get("transcript") else {}
        row = {
            "id": cid,
            "input": text,
            "ok": tts.get("ok"),
            "request_id": tts.get("request_id"),
            "warnings": tts.get("warnings", []),
            "error": tts.get("error"),
            "transcript": qa.get("transcript", ""),
            "insertions": wer_info.get("insertions", 0),
        }
        rows.append(row)
        print(f"  {cid:<22} ok={row['ok']} warn={row['warnings']} ins={row['insertions']} tx={row['transcript']}", flush=True)
    return rows


def build_markdown(data: dict[str, Any]) -> str:
    lines = ["## 7. Wild Adversarial Harnesses (`benchmarks/wild_harnesses.py`)", ""]

    # Telephone Game
    lines.append("### A. The Telephone Game (`TTS → STT × 4` Generations)")
    for name, info in data["telephone"].items():
        lines.append(f"\n**{name}** — Seed: `{info['seed']}`")
        lines.append("| Gen | WER vs Seed | CER vs Seed | Transcript | `request_id` |")
        lines.append("| --- | --- | --- | --- | --- |")
        for c in info["chain"]:
            tx = c["transcript"].replace("|", "/")
            lines.append(f"| {c['gen']} | {c['wer_vs_seed']:.3f} | {c['cer_vs_seed']:.3f} | {tx} | `{c['request_id'] or 'N/A'}` |")

    # 8-Emotion Matrix
    lines.append("\n### B. 8-Emotion Acoustic Separation Matrix")
    lines.append(f"Neutral line: `{NEUTRAL_LINE}` (`aparna_en_companion`, `en-IN`)")
    lines.append("| Tag | Duration (s) | RMS (dBFS) | HF Breathiness | Drift (dB) | Leak | `request_id` |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for r in data["emotions"]:
        lines.append(
            f"| `{r['tag']}` | {r['duration_s']} | {r['rms_dbfs']} | {r['breathiness_ratio']} | "
            f"{r['whisper_fade_db']} | {'YES' if r['tag_leak_detected'] else 'NO'} | `{r['request_id'] or 'N/A'}` |"
        )

    # Tag Smuggling
    lines.append("\n### C. Tag-Smuggling & Parser Security Fuzzing")
    lines.append("| Case | Warnings | Insertions | Transcript | `request_id` |")
    lines.append("| --- | --- | --- | --- | --- |")
    for r in data["fuzzing"]:
        w = "; ".join(r["warnings"]) if r["warnings"] else "none"
        tx = (r["transcript"] or "").replace("|", "/")
        lines.append(f"| `{r['id']}` | {w} | {r['insertions']} | {tx} | `{r['request_id'] or 'N/A'}` |")

    return "\n".join(lines) + "\n"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    data = {
        "telephone": run_telephone_game(),
        "emotions": run_emotion_matrix(),
        "fuzzing": run_tag_smuggling(),
    }
    OUT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    md = build_markdown(data)
    OUT_MD.write_text(md, encoding="utf-8")
    print(f"\nSaved {OUT_JSON} and {OUT_MD}")


if __name__ == "__main__":
    main()

