"""Auto-generate a populated FEEDBACK_REPORT.md from benchmarks/results.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RESULTS_PATH = PROJECT_ROOT / "benchmarks" / "results.json"
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "FEEDBACK_REPORT.md"


def generate_feedback_report(
    results_path: str | Path = DEFAULT_RESULTS_PATH,
    output_path: str | Path = DEFAULT_OUTPUT_PATH,
) -> str:
    """Read benchmarks/results.json and write a populated FEEDBACK_REPORT.md."""
    results_file = Path(results_path)
    if not results_file.exists():
        raise FileNotFoundError(f"Could not find {results_path}. Run benchmarks first.")

    rows: list[dict[str, Any]] = json.loads(results_file.read_text(encoding="utf-8"))
    if not rows:
        raise ValueError(f"{results_path} is empty.")

    total = len(rows)
    passed = sum(1 for r in rows if r.get("ok"))
    failed = total - passed
    with_warnings = sum(1 for r in rows if r.get("warnings"))
    with_leaks = sum(1 for r in rows if r.get("tag_leak_detected"))

    latencies = [r["latency_ms"] for r in rows if r.get("latency_ms") is not None]
    avg_lat = f"{sum(latencies) / len(latencies):.0f} ms" if latencies else "N/A"
    min_lat = f"{min(latencies):.0f} ms" if latencies else "N/A"
    max_lat = f"{max(latencies):.0f} ms" if latencies else "N/A"

    overlaps = [
        r["word_overlap_ratio"]
        for r in rows
        if r.get("word_overlap_ratio") is not None
    ]
    avg_overlap = f"{sum(overlaps) / len(overlaps):.2%}" if overlaps else "N/A"

    def _fmt_warnings(w: Any) -> str:
        if not w:
            return "none"
        if isinstance(w, list):
            return "; ".join(str(x) for x in w)
        return str(w)

    def _clip_name(row: dict[str, Any]) -> str:
        path_str = row.get("out_path") or row.get("audio_path")
        return Path(path_str).name if path_str else "_none_"

    def _escape(val: Any) -> str:
        return str(val or "").replace("|", "\\|").replace("\n", " ").strip()

    # Build main issue/results table
    table_lines = [
        "| ID | Take | Category | Speaker | Language | `request_id` | Audio Clip | Latency (ms) | Warnings | STT Leak | Human Rating | Observed vs Expected |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        leak_flag = (
            f"YES ({', '.join(r.get('leaked_tags', []))})"
            if r.get("tag_leak_detected")
            else "NO"
        )
        human_rating = r.get("human_rating") or "_Performed / Weak / Skipped_"
        obs = r.get("notes") or r.get("error") or r.get("expected_behavior") or "_add listening notes_"
        table_lines.append(
            f"| `{_escape(r.get('id'))}` "
            f"| {r.get('take', 1)} "
            f"| `{_escape(r.get('category'))}` "
            f"| `{_escape(r.get('speaker'))}` "
            f"| `{_escape(r.get('language_code'))}` "
            f"| `{_escape(r.get('request_id') or 'N/A')}` "
            f"| `{_clip_name(r)}` "
            f"| {r.get('latency_ms', 'N/A')} "
            f"| {_escape(_fmt_warnings(r.get('warnings')))} "
            f"| {leak_flag} "
            f"| {human_rating} "
            f"| {_escape(obs)} |"
        )

    # Pull Odia / Malayalam fallback entries automatically
    fallback_rows = [
        r for r in rows if r.get("language_code") in {"od-IN", "ml-IN"}
    ]
    if fallback_rows:
        fallback_section = "\n".join(
            f"- **{r.get('language_code')} — `{r.get('id')}` (`{r.get('speaker')}`):**\n"
            f"  - Status / `request_id`: `{'OK' if r.get('ok') else 'ERR'}` / `{r.get('request_id') or 'N/A'}`\n"
            f"  - Audio clip: `{_clip_name(r)}`\n"
            f"  - Warnings returned: `{_fmt_warnings(r.get('warnings'))}`\n"
            f"  - Accent, script fidelity, and dropped syllables: _{r.get('notes') or 'add listening notes'}_"
            for r in fallback_rows
        )
    else:
        fallback_section = "_No `od-IN` or `ml-IN` runs found in `results.json` yet._"

    md = f"""# KathaDirector — Beta Tester Feedback Report

## 1. Environment

- **Project:** KathaDirector (Sarvam Year-End Hackathon — Beta Testers Track)
- **Model Evaluated:** Sarvam's latest TTS model
- **Director Model:** Sarvam 105B
- **QA / Verification Model:** Saaras Speech-to-Text
- **SDK Version:** `sarvamai==0.1.54a1`
- **Python Version:** 3.10+
- **Client Timeout:** `90` seconds
- **Input Limit Enforced:** `<= 500` characters per request (including tags)

## 2. Summary Metrics

| Metric | Value |
| --- | --- |
| Total takes evaluated | {total} |
| Successful TTS calls | {passed} |
| Failed TTS calls | {failed} |
| Takes with API warnings | {with_warnings} |
| Takes with STT tag leakage | {with_leaks} |
| Average TTS latency | {avg_lat} |
| Min / Max TTS latency | {min_lat} / {max_lat} |
| Average Saaras word overlap | {avg_overlap} |

## 3. Detailed Test Log & Reproducible Issues

{chr(10).join(table_lines)}

## 4. Regional Voice Fallback Observations (Odia / Malayalam)

{fallback_section}

## 5. Additional Findings — Director Model (`sarvam-105b`)

While building the Audio Studio script director, we observed three reproducible behaviors on `sarvam-105b` worth flagging alongside the TTS benchmark:

1. **High reasoning-token overhead on structured JSON tasks:**
   - Even with `reasoning_effort="low"` and `max_tokens=4000`, a simple 2–4 scene Hindi JSON prompt hit `finish_reason: "length"` with `3,999 / 4,000` tokens consumed by `reasoning_tokens` and returned `content: None`.
   - On a shorter 2-line test, `1,582 / 1,668` completion tokens (~95%) were spent in reasoning.
2. **Malformed JSON in `json_object` mode:**
   - With `response_format={{"type": "json_object"}}`, `sarvam-105b` occasionally returned invalid JSON syntax (e.g., `"language_code: "    : "hi-IN"`) and hallucinated a speaker ID (`"mukul_json_error"`), requiring a tolerant client-side parser and voice allowlist check.
3. **No `reasoning_effort="none"` option:**
   - Passing `reasoning_effort="none"` returned HTTP `400` (`Input should be 'low', 'medium' or 'high'`; `request_id`: `20261225_774c0856-4269-4188-9514-6a06c38873f5`). Allowing a non-reasoning / `"none"` mode would make low-latency structured JSON pipelines (like real-time script direction) much faster and cheaper.

*(Note: part of the initial fallback was also on our app side—we hadn't set `reasoning_effort="low"`, `response_format={{"type": "json_object"}}`, or a high enough `max_tokens`—and we fixed that plus added strict speaker/language validation in `director.py`.)*

## 6. Deep Probe Discoveries (Undocumented TTS Behaviors)

A 13-probe surgical suite (`benchmarks/deep_probe.py`) uncovered 5 previously undocumented behaviors:

1. **Hidden server-side semantic tag aliasing (`unlisted_excited`, `request_id`: `20261226_b3531cc2-7e94-4bd6-af44-6e1eb4a35c3b`):**
   - `<excited>` silently resolved to `<happy>` (`'excited' tag was resolved to '<happy>'`).
   - `[GIGGLE]` silently resolved to `[LAUGH]` (`'GIGGLE' tag was resolved to '[LAUGH]'`).
   - In contrast, `[YAWN]` returned `warnings: []` and leaked `"You're on."` into audio — the alias dictionary covers some unlisted tags but misses others.
2. **Symmetric A/B proof of strict `last-tag-wins` conflict resolution:**
   - `<whisper><sad>` → `<sad>` (`2.64s`, `20261226_34996d5a-3fd8-47dc-bfdc-8cf0ae963c18`) vs. `<sad><whisper>` → `<whisper>` (`3.52s`, `+33%` longer, `20261226_bf75f0ce-e6c4-4601-a7f8-a1bbd3ffe3f5`).
   - `<happy><angry>` → `<angry>` (`2.72s`, `20261226_1606c202-f5b6-4f49-974d-a5aa9c646840`) vs. `<angry><happy>` → `<happy>` (`3.04s`, `20261226_826e44b5-6882-4ae1-9c7b-b5b5dab5c39e`).
3. **TTS ↔ sync Saaras STT 30-second duration mismatch (`bound_500_hi`):**
   - A valid 500-char Devanagari prompt (`1,292` UTF-8 bytes) succeeded on TTS (`48.74s` audio, `20261226_99f419e9-f6da-4ba6-bc3d-bca5b481ff49`) but **failed HTTP `400` on sync Saaras STT** (`Audio duration exceeds the maximum limit of 30 seconds`; `20261226_5bf49d59-969e-4c4f-8655-5a53b5eedd91`).
   - Teams building TTS → sync STT QA pipelines must chunk Indic text below ~300–350 chars or use the batch STT API.
4. **Exact linear `pace` scaling with slow-pace prosody break:**
   - `pace=0.5` produced `8.27s` (`20261226_11a2a9e0-3b20-4065-b890-3883d4b73e24`) vs. `pace=2.0` at `2.07s` (`20261226_78e3319b-f874-43d1-8550-bcf3131f7dd0`) — an exact **`3.995×`** ratio (`4.0×` expected).
   - At `pace=0.5`, Saaras split the sentence (`"minimum speaking pace. Boundary right now."`), indicating a mid-clause pause artifact at extreme slow speeds.
5. **Case-insensitive tags & cross-lingual `bn-IN`/`gu-IN` sound tags passed cleanly:**
   - `<WHISPER>`, `[laugh]`, Bengali `[LAUGH]` (`bimal_bn_suspense`, `20261226_2e6f7684-bd6e-4880-8d6f-7c4981697c8c`), and Gujarati `[CRY]` (`pooja_gu_conversational`, `20261226_881e7439-8af7-45a8-bd69-ab0f95a2726c`) all returned `ok: True`, `warnings: []`, and clean transcripts.

## 7. Feature Suggestions

- Expose structured warning codes (e.g., unsupported tag, cross-lingual voice fallback, truncation) so automated QA harnesses can categorize issues reliably.
- Improve take-to-take consistency for rare non-verbal sound tags (`[CRY]`, `[COUGH]`) and emotion transitions (`<sad>` -> `<happy>`).
- Maintain `<whisper>` prosody evenly across longer 300–450 character passages without drifting back to full voice.
- Add dedicated native voices for Odia (`od-IN`) and Malayalam (`ml-IN`) to complement the existing regional narration lineup.
- Provide an optional strict-tag validation flag that strips or rejects unknown/closing tags instead of reading them aloud.
"""

    Path(output_path).write_text(md, encoding="utf-8")
    return md


if __name__ == "__main__":
    generate_feedback_report()
    print(f"Updated {DEFAULT_OUTPUT_PATH}")

