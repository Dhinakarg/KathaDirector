"""Batch CLI runner for KathaDirector adversarial TTS stress-testing.

Usage:
    python benchmarks/run_benchmarks.py --limit 5
    python benchmarks/run_benchmarks.py --category flaky_tags
    python benchmarks/run_benchmarks.py
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Ensure project root is importable when invoked from anywhere
BENCHMARKS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BENCHMARKS_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv

load_dotenv(PROJECT_ROOT / ".env")

from qa_checker import check_audio
from tts_client import synthesize_clip

PROMPTS_PATH = BENCHMARKS_DIR / "prompts.json"
AUDIO_DIR = BENCHMARKS_DIR / "audio_samples"
RESULTS_JSON_PATH = BENCHMARKS_DIR / "results.json"
RESULTS_CSV_PATH = BENCHMARKS_DIR / "results.csv"

CSV_FIELDS = [
    "timestamp",
    "id",
    "take",
    "category",
    "language_code",
    "speaker",
    "ok",
    "latency_ms",
    "char_count",
    "request_id",
    "warnings",
    "tag_leak_detected",
    "leaked_tags",
    "word_overlap_ratio",
    "audio_path",
    "error",
    "qa_error",
    "text",
    "transcript",
    "expected_behavior",
]


def load_prompts(prompts_path: Path = PROMPTS_PATH) -> list[dict[str, Any]]:
    with prompts_path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError(f"Expected a JSON list in {prompts_path}")
    return data


def load_existing_results(results_path: Path = RESULTS_JSON_PATH) -> list[dict[str, Any]]:
    if not results_path.exists():
        return []
    try:
        with results_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def save_results(
    results: list[dict[str, Any]],
    json_path: Path = RESULTS_JSON_PATH,
    csv_path: Path = RESULTS_CSV_PATH,
) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    with json_path.open("w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in results:
            csv_row = {}
            for field in CSV_FIELDS:
                val = row.get(field, "")
                if isinstance(val, list):
                    val = "; ".join(str(x) for x in val)
                csv_row[field] = val
            writer.writerow(csv_row)


def print_summary(records: list[dict[str, Any]]) -> None:
    total = len(records)
    if total == 0:
        print("No benchmark records executed.")
        return

    passed = sum(1 for r in records if r.get("ok"))
    failed = total - passed
    warnings_count = sum(1 for r in records if r.get("warnings"))
    leaks_count = sum(1 for r in records if r.get("tag_leak_detected"))
    latencies = [r["latency_ms"] for r in records if r.get("ok") and r.get("latency_ms", 0) > 0]
    avg_latency = int(sum(latencies) / len(latencies)) if latencies else 0

    print("\n" + "=" * 78)
    print("KathaDirector Benchmark Summary")
    print("=" * 78)
    print(f"Total takes run  : {total}")
    print(f"Passed (TTS ok)  : {passed}")
    print(f"Failed (TTS err) : {failed}")
    print(f"With warnings    : {warnings_count}")
    print(f"Tag leaks found  : {leaks_count}")
    print(f"Avg TTS latency  : {avg_latency} ms")
    print("-" * 78)
    print(f"{'ID':<28} {'Take':<5} {'Lang':<7} {'OK':<5} {'ms':<7} {'Leak':<6} {'Warn':<5}")
    print("-" * 78)
    for r in records:
        print(
            f"{str(r.get('id', ''))[:27]:<28} "
            f"{str(r.get('take', 1)):<5} "
            f"{str(r.get('language_code', '')):<7} "
            f"{'YES' if r.get('ok') else 'NO':<5} "
            f"{str(r.get('latency_ms', 0)):<7} "
            f"{'LEAK' if r.get('tag_leak_detected') else '-':<6} "
            f"{str(len(r.get('warnings', []))):<5}"
        )
    print("=" * 78)
    print(f"Saved JSON: {RESULTS_JSON_PATH}")
    print(f"Saved CSV : {RESULTS_CSV_PATH}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run KathaDirector adversarial stress-test prompts against Sarvam's latest TTS model."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of prompts to run (from the filtered set).",
    )
    parser.add_argument(
        "--category",
        type=str,
        default=None,
        help="Only run prompts matching this exact category.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite results.json/results.csv instead of appending to existing records.",
    )
    args = parser.parse_args()

    prompts = load_prompts()
    if args.category:
        prompts = [p for p in prompts if p.get("category") == args.category]
        if not prompts:
            print(f"No prompts found for category '{args.category}'.")
            return 1

    if args.limit is not None:
        prompts = prompts[: max(0, args.limit)]

    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    all_results: list[dict[str, Any]] = [] if args.overwrite else load_existing_results()
    new_records: list[dict[str, Any]] = []

    print(f"Running {len(prompts)} prompt(s)...")
    for prompt in prompts:
        prompt_id = prompt["id"]
        takes = int(prompt.get("takes", 1))
        for take in range(1, takes + 1):
            out_file = AUDIO_DIR / f"{prompt_id}_take{take}.wav"
            print(
                f" -> [{prompt['category']}] {prompt_id} (take {take}/{takes}, "
                f"{prompt['language_code']}, {prompt['speaker']})..."
            )
            tts_res = synthesize_clip(
                text=prompt["text"],
                language_code=prompt["language_code"],
                speaker=prompt["speaker"],
                out_path=str(out_file),
            )

            qa_res: dict[str, Any] = {
                "transcript": "",
                "tag_leak_detected": False,
                "leaked_tags": [],
                "word_overlap_ratio": 0.0,
                "error": None,
            }
            if tts_res.get("ok"):
                qa_res = check_audio(
                    wav_path=tts_res["out_path"],
                    original_text=prompt["text"],
                    language_code=prompt["language_code"],
                )

            rel_audio_path = (
                str(Path("benchmarks") / "audio_samples" / out_file.name).replace("\\", "/")
                if tts_res.get("ok")
                else ""
            )

            record: dict[str, Any] = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "id": prompt_id,
                "take": take,
                "category": prompt.get("category", ""),
                "language_code": prompt.get("language_code", ""),
                "speaker": prompt.get("speaker", ""),
                "ok": bool(tts_res.get("ok")),
                "latency_ms": int(tts_res.get("latency_ms", 0)),
                "char_count": int(tts_res.get("char_count", len(prompt["text"]))),
                "request_id": tts_res.get("request_id"),
                "warnings": tts_res.get("warnings", []),
                "tag_leak_detected": bool(qa_res.get("tag_leak_detected")),
                "leaked_tags": qa_res.get("leaked_tags", []),
                "word_overlap_ratio": float(qa_res.get("word_overlap_ratio", 0.0)),
                "audio_path": rel_audio_path,
                "error": tts_res.get("error"),
                "qa_error": qa_res.get("error"),
                "text": prompt.get("text", ""),
                "transcript": qa_res.get("transcript", ""),
                "expected_behavior": prompt.get("expected_behavior", ""),
            }
            new_records.append(record)
            all_results.append(record)
            # Persist incrementally so partial runs are never lost
            save_results(all_results)

    print_summary(new_records)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

