"""20x Statistical Failure-Rate Replication Harness (DO NOT commit until user asks).

Reruns the 5 highest-severity Round 6 bugs 20 times EACH (100 live runs total)
to turn qualitative anecdotes into exact, reproducible failure rates
(e.g., "G02 dropped second '1998': X/20 runs").

Separates `api_ok` from `bug_reproduced` and stores every `request_id` +
transcript in benchmarks/failure_rates_20x.json and
benchmarks/FAILURE_RATES_20X_REPORT.md.
"""

from __future__ import annotations

import concurrent.futures
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
load_dotenv(PROJECT_ROOT / ".env")

from qa_checker import check_audio
from tts_client import synthesize_clip

OUT_DIR = PROJECT_ROOT / "benchmarks" / "audio_samples" / "repro_20x"
RESULTS_JSON = PROJECT_ROOT / "benchmarks" / "failure_rates_20x.json"
REPORT_MD = PROJECT_ROOT / "benchmarks" / "FAILURE_RATES_20X_REPORT.md"

N_RUNS = 20

CASES: list[dict[str, Any]] = [
    {
        "id": "G02_1998_4way",
        "text": "In 1998, 1998 people paid $19.98 at 19:08.",
        "desc": "Drops second '1998' (< 2 occurrences of '1998' in transcript)",
    },
    {
        "id": "G03_abbrev_ctx",
        "text": "Dr. Rao lives on St. John's Dr. near St. Mary's St.",
        "desc": "Expands second 'Dr.' (Drive) as 'Doctor' (>= 2 occurrences of 'doctor')",
    },
    {
        "id": "G04_roman_units",
        "text": "King Charles III prescribed 5 mg/kg for Chapter IV.",
        "desc": "Reads 'mg/kg' slash as 'by' instead of 'per'",
    },
    {
        "id": "G07_single_char",
        "text": "A",
        "desc": "Single char 'A' distorted or returns API quality warning",
    },
    {
        "id": "G09_messy_html_md",
        "text": "**Wait** <b>now</b> don't_go",
        "desc": "Reads HTML angle brackets aloud as 'less than'/'greater than'",
    },
]


def _check_bug(case_id: str, transcript: str, warnings: list[Any]) -> bool:
    t = (transcript or "").lower()
    if case_id == "G02_1998_4way":
        return len(re.findall(r"1998|nineteen ninety[- ]?eight", t)) < 2
    if case_id == "G03_abbrev_ctx":
        return len(re.findall(r"\bdoctor\b", t)) >= 2
    if case_id == "G04_roman_units":
        return bool(re.search(r"\bby\b", t))
    if case_id == "G07_single_char":
        cleaned = re.sub(r"[^a-z]", "", t)
        return (cleaned != "a") or bool(warnings)
    if case_id == "G09_messy_html_md":
        return ("less than" in t) or ("greater than" in t) or ("underscore" in t)
    return False


def _run_one(case: dict[str, Any], k: int) -> dict[str, Any]:
    cid = case["id"]
    out_wav = OUT_DIR / f"{cid}_r{k:02d}.wav"
    tts = synthesize_clip(
        text=case["text"],
        language_code="en-IN",
        speaker="aparna_en_companion",
        out_path=str(out_wav),
    )
    api_ok = bool(tts.get("ok"))
    warnings = list(tts.get("warnings") or [])
    transcript = ""
    stt_ok = False
    bug_hit = False
    if api_ok and out_wav.exists():
        qa = check_audio(str(out_wav), case["text"], "en-IN")
        transcript = str(qa.get("transcript") or "").strip()
        stt_ok = bool(transcript)
        if stt_ok:
            bug_hit = _check_bug(cid, transcript, warnings)
    return {
        "case_id": cid,
        "run": k,
        "api_ok": api_ok,
        "stt_ok": stt_ok,
        "bug_reproduced": bug_hit,
        "warnings": warnings,
        "request_id": tts.get("request_id"),
        "latency_ms": tts.get("latency_ms"),
        "transcript": transcript,
        "wav": out_wav.name if api_ok else None,
        "error": tts.get("error"),
    }


def main() -> None:
    t0 = time.perf_counter()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    all_rows: list[dict[str, Any]] = []
    summary: list[dict[str, Any]] = []

    for case in CASES:
        print(f"\n=== {case['id']} (n={N_RUNS}) ===")
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
            rows = list(ex.map(lambda k: _run_one(case, k), range(1, N_RUNS + 1)))
        all_rows.extend(rows)
        verified = [r for r in rows if r["api_ok"] and r["stt_ok"]]
        hits = sum(1 for r in verified if r["bug_reproduced"])
        warns = sum(1 for r in rows if r["warnings"])
        rate = round(100.0 * hits / len(verified), 1) if verified else 0.0
        sample_hit = next((r for r in verified if r["bug_reproduced"]), None)
        s = {
            "case_id": case["id"],
            "desc": case["desc"],
            "text": case["text"],
            "n_total": N_RUNS,
            "n_api_ok": sum(1 for r in rows if r["api_ok"]),
            "n_stt_verified": len(verified),
            "n_bug_reproduced": hits,
            "failure_rate_pct": rate,
            "n_warnings": warns,
            "sample_request_id": sample_hit["request_id"] if sample_hit else None,
            "sample_transcript": sample_hit["transcript"] if sample_hit else None,
        }
        summary.append(s)
        print(f"  => BUG REPRODUCED: {hits}/{len(verified)} ({rate}%) | warnings={warns}/{N_RUNS}")

    elapsed = round(time.perf_counter() - t0, 1)
    RESULTS_JSON.write_text(
        json.dumps({"elapsed_s": elapsed, "summary": summary, "rows": all_rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    lines = [
        "## 13. 20× Statistical Failure-Rate Replication (`benchmarks/failure_rates_20x.py`)",
        "",
        f"Executed `100` live runs (`5` cases × `20` repetitions) in `{elapsed}s`. Separates `api_ok` from `stt_verified` and exact `bug_reproduced` rates.",
        "",
        "| Case | Defect Checked | Failure Rate | API OK | Verified (STT) | Warnings | Sample `request_id` | Sample Transcript |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for s in summary:
        tr = (s["sample_transcript"] or "").replace("|", "\\|").replace("\n", " ")[:75]
        lines.append(
            f"| `{s['case_id']}` | {s['desc']} | **`{s['n_bug_reproduced']}/{s['n_stt_verified']}` ({s['failure_rate_pct']}%)** | "
            f"{s['n_api_ok']}/{s['n_total']} | {s['n_stt_verified']}/{s['n_total']} | {s['n_warnings']}/{s['n_total']} | "
            f"`{s['sample_request_id']}` | {tr} |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nDONE in {elapsed}s -> {REPORT_MD}")


if __name__ == "__main__":
    main()

