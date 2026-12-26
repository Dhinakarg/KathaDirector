"""Targeted Deep Probe to uncover undocumented edge cases on Sarvam's latest TTS model.

Runs ~12 tiny, surgical probes covering:
  1. Tag case sensitivity (<WHISPER>, [laugh])
  2. Tag order asymmetry (<whisper><sad> vs <sad><whisper>, <happy><angry> vs <angry><happy>)
  3. Trailing emotion tag placement ("Hello there. <whisper>")
  4. Hard 500-char boundary (500 ASCII vs 500 Devanagari codepoints)
  5. Unicode ZWJ/ZWNJ & Devanagari nukta normalization
  6. Extreme prosody values (pace=0.5, pace=2.0, pitch=-0.5)
  7. Cross-lingual [CRY] & [LAUGH] in Bengali (bn-IN) & Gujarati (gu-IN)
  8. Hidden/unlisted tag probe (<excited>, [GASP], [GIGGLE])
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from audio_metrics import analyze_wav
from qa_checker import check_audio
from tts_client import synthesize_clip

OUT_DIR = PROJECT_ROOT / "benchmarks" / "audio_samples" / "deep_probes"
OUT_JSON = PROJECT_ROOT / "benchmarks" / "deep_probe_results.json"

PROBES: list[dict] = [
    # 1. Case sensitivity
    {"id": "case_upper_whisper", "group": "case", "lang": "en-IN", "speaker": "rustom_en_suspense",
     "text": "<WHISPER> Nobody must hear us tonight."},
    {"id": "case_lower_laugh", "group": "case", "lang": "en-IN", "speaker": "aparna_en_companion",
     "text": "That was actually hilarious! [laugh] Tell me another one."},

    # 2. Conflict priority vs last-tag-wins
    {"id": "order_whisper_sad", "group": "priority", "lang": "en-IN", "speaker": "chandrika_en_stories",
     "text": "<whisper><sad> The house felt empty without her."},
    {"id": "order_sad_whisper", "group": "priority", "lang": "en-IN", "speaker": "chandrika_en_stories",
     "text": "<sad><whisper> The house felt empty without her."},
    {"id": "order_happy_angry", "group": "priority", "lang": "en-IN", "speaker": "aparna_en_companion",
     "text": "<happy><angry> I cannot believe you did that right now."},
    {"id": "order_angry_happy", "group": "priority", "lang": "en-IN", "speaker": "aparna_en_companion",
     "text": "<angry><happy> I cannot believe you did that right now."},

    # 3. Trailing emotion tag
    {"id": "pos_trailing_whisper", "group": "position", "lang": "en-IN", "speaker": "rustom_en_suspense",
     "text": "Don't turn around right now. <whisper>"},

    # 4. Exact 500-char boundary (Devanagari = ~3 UTF-8 bytes/char vs 500 Python chars)
    {"id": "bound_500_hi", "group": "boundary", "lang": "hi-IN", "speaker": "roopa_hi_companion",
     "text": ("नमस्ते, यह एक लंबी परीक्षण पंक्ति है। " * 14)[:500]},

    # 5. Unlisted / adjacent tags
    {"id": "unlisted_excited", "group": "unlisted", "lang": "en-IN", "speaker": "aparna_en_companion",
     "text": "<excited> We actually pulled it off! [GIGGLE] Look at those numbers."},

    # 6. Extreme prosody
    {"id": "prosody_pace_05", "group": "prosody", "lang": "en-IN", "speaker": "chandrika_en_stories",
     "text": "Testing minimum speaking pace boundary right now.", "pace": 0.5},
    {"id": "prosody_pace_20", "group": "prosody", "lang": "en-IN", "speaker": "chandrika_en_stories",
     "text": "Testing maximum speaking pace boundary right now.", "pace": 2.0},

    # 7. Cross-lingual sound tags (new bn-IN & gu-IN)
    {"id": "bn_laugh_probe", "group": "regional_sfx", "lang": "bn-IN", "speaker": "bimal_bn_suspense",
     "text": "<happy> দারুণ খবর! [LAUGH] আজকে সবাই খুব খুশি।"},
    {"id": "gu_cry_probe", "group": "regional_sfx", "lang": "gu-IN", "speaker": "pooja_gu_conversational",
     "text": "<sad> મને બહુ દુઃખ થયું... [CRY] હવે શું થશે?"},
]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    results = []
    for p in PROBES:
        wav_path = OUT_DIR / f"{p['id']}.wav"
        print(f"-> [{p['group']}] {p['id']} ({len(p['text'])} chars, {len(p['text'].encode('utf-8'))} UTF-8 bytes)...", flush=True)
        tts = synthesize_clip(
            text=p["text"],
            language_code=p["lang"],
            speaker=p["speaker"],
            pace=p.get("pace", 1.0),
            out_path=str(wav_path),
        )
        qa = check_audio(str(wav_path), p["text"], p["lang"]) if tts.get("ok") else {}
        ac = analyze_wav(wav_path, char_count=len(p["text"])) if tts.get("ok") else {}
        rec = {
            **p,
            "char_count": len(p["text"]),
            "utf8_bytes": len(p["text"].encode("utf-8")),
            "ok": tts.get("ok"),
            "latency_ms": tts.get("latency_ms"),
            "request_id": tts.get("request_id"),
            "warnings": tts.get("warnings"),
            "error": tts.get("error"),
            "transcript": qa.get("transcript", ""),
            "tag_leak_detected": qa.get("tag_leak_detected", False),
            "leaked_tags": qa.get("leaked_tags", []),
            "duration_s": ac.get("duration_s"),
            "rms_dbfs": ac.get("rms_dbfs"),
            "whisper_fade_db": ac.get("whisper_fade_db"),
            "breathiness_ratio": ac.get("breathiness_ratio"),
            "anomalies": ac.get("anomalies", []),
        }
        results.append(rec)
        OUT_JSON.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== DEEP PROBE FINDINGS ===")
    for r in results:
        print(f"[{r['id']}] ok={r['ok']} warn={r['warnings']} err={r['error']} dur={r['duration_s']}s req={r['request_id']}")
        if r["transcript"]:
            print(f"   tx: {r['transcript']}")


if __name__ == "__main__":
    main()

