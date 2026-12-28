"""Fast Starlette + Uvicorn backend for KathaDirector Red-Team Lab & Studio.

Serves a modern zero-build HTML/JS/Chart.js interface (`static/index.html`) and
exposes JSON API endpoints for benchmarks, acoustic DSP analysis, live Sarvam
105B script direction, TTS synthesis, Saaras QA, rating persistence, and report
export.

Run:
    python server.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import uvicorn
from dotenv import load_dotenv
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse
from starlette.routing import Route

from audio_metrics import analyze_wav, compute_cross_take_stats
from benchmarks.export_report import generate_feedback_report
from doc_voice import dictate_audio_bytes, parse_script_document
from director import (
    ALLOWED_EMOTION_TAGS,
    ALLOWED_SOUND_TAGS,
    DEFAULT_VOICE_BY_LANG,
    DIRECTOR_MODELS,
    direct_script,
)
from ml_qa import score_records
from prism_judge import judge_tts_take, suggest_emotion_tag
from qa_checker import check_audio, compute_wer_cer
from shield import shield_text
from translator import translate_scene_text
from voice_agent import get_voice_agent_config, run_pitch_agent_turn
from tts_client import (
    ALL_VOICE_IDS,
    LANGUAGE_OPTIONS,
    MAX_TTS_CHARS,
    VOICES_BY_CATEGORY,
    synthesize_clip,
)

PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")

STATIC_DIR = PROJECT_ROOT / "static"
RESULTS_JSON_PATH = PROJECT_ROOT / "benchmarks" / "results.json"
BENCH_AUDIO_DIR = PROJECT_ROOT / "benchmarks" / "audio_samples"
TMP_AUDIO_DIR = PROJECT_ROOT / "tmp_audio"
FEEDBACK_REPORT_PATH = PROJECT_ROOT / "FEEDBACK_REPORT.md"


def _load_results() -> list[dict[str, Any]]:
    if not RESULTS_JSON_PATH.exists():
        return []
    try:
        data = json.loads(RESULTS_JSON_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_results(records: list[dict[str, Any]]) -> None:
    RESULTS_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_JSON_PATH.write_text(
        json.dumps(records, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _enrich_records(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    enriched: list[dict[str, Any]] = []
    for idx, r in enumerate(records):
        item = dict(r)
        item["_index"] = idx
        rel_path = item.get("audio_path") or item.get("out_path") or ""
        wav_file = PROJECT_ROOT / rel_path if rel_path else None
        if wav_file and wav_file.exists():
            item["acoustics"] = analyze_wav(wav_file, char_count=int(item.get("char_count", 0)))
            item["audio_url"] = f"/api/audio/bench/{wav_file.name}"
        else:
            item["acoustics"] = {"ok": False, "error": "Clip not found"}
            item["audio_url"] = None

        # Industry-standard RTF & WER/CER/S-D-I metrics (0 API credits)
        dur = item["acoustics"].get("duration_s", 0.0) if item["acoustics"].get("ok") else 0.0
        item["rtf"] = round((float(item.get("latency_ms", 0)) / 1000.0) / dur, 3) if dur > 0 else None
        wer_info = compute_wer_cer(str(item.get("text", "")), str(item.get("transcript", "")))
        item.update(wer_info)
        enriched.append(item)

    score_records(enriched)

    latencies = [r.get("latency_ms", 0) for r in enriched if r.get("ok") and r.get("latency_ms", 0) > 0]
    lat_sorted = sorted(latencies)
    p50 = lat_sorted[len(lat_sorted) // 2] if lat_sorted else 0
    p95 = lat_sorted[min(len(lat_sorted) - 1, int(len(lat_sorted) * 0.95))] if lat_sorted else 0

    overlaps = [float(r.get("word_overlap_ratio", 0.0)) for r in enriched if r.get("ok")]
    rtfs = [float(r["rtf"]) for r in enriched if r.get("rtf") is not None]
    wers = [
        float(r.get("wer", 0.0))
        for r in enriched
        if r.get("ok") and r.get("category") not in {"code_mixed", "normalization"}
    ]
    qa_scores = [int(r.get("qa_score", 0)) for r in enriched if r.get("ok")]
    ml_anomalies = sum(1 for r in enriched if r.get("ml_anomaly_score", 0) > 55)
    summary = {
        "total": len(enriched),
        "passed": sum(1 for r in enriched if r.get("ok")),
        "failed": sum(1 for r in enriched if not r.get("ok")),
        "warnings": sum(1 for r in enriched if r.get("warnings")),
        "leaks": sum(1 for r in enriched if r.get("tag_leak_detected")),
        "rated": sum(1 for r in enriched if r.get("human_rating")),
        "avg_latency_ms": int(sum(latencies) / len(latencies)) if latencies else 0,
        "min_latency_ms": min(latencies) if latencies else 0,
        "max_latency_ms": max(latencies) if latencies else 0,
        "p50_latency_ms": p50,
        "p95_latency_ms": p95,
        "avg_rtf": round(sum(rtfs) / len(rtfs), 3) if rtfs else 0.0,
        "avg_wer": round(sum(wers) / len(wers), 3) if wers else 0.0,
        "avg_overlap": round(sum(overlaps) / len(overlaps), 3) if overlaps else 0.0,
        "avg_qa_score": int(round(sum(qa_scores) / len(qa_scores))) if qa_scores else 0,
        "ml_anomalies": ml_anomalies,
        "api_connected": bool(os.getenv("SARVAM_API_KEY")),
        "cross_take": compute_cross_take_stats(enriched),
    }
    return enriched, summary


async def index(_: Request) -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


async def api_meta(_: Request) -> JSONResponse:
    return JSONResponse(
        {
            "api_connected": bool(os.getenv("SARVAM_API_KEY")),
            "voices": VOICES_BY_CATEGORY,
            "all_voice_ids": ALL_VOICE_IDS,
            "languages": LANGUAGE_OPTIONS,
            "default_voice_by_lang": DEFAULT_VOICE_BY_LANG,
            "emotion_tags": ALLOWED_EMOTION_TAGS,
            "sound_tags": ALLOWED_SOUND_TAGS,
            "director_models": DIRECTOR_MODELS,
            "voice_agent": get_voice_agent_config(),
            "max_tts_chars": MAX_TTS_CHARS,
        }
    )


async def api_results(_: Request) -> JSONResponse:
    records = _load_results()
    enriched, summary = _enrich_records(records)
    return JSONResponse({"summary": summary, "records": enriched})


async def api_rate(request: Request) -> JSONResponse:
    body = await request.json()
    idx = int(body.get("index", -1))
    rating = str(body.get("human_rating", "")).strip()
    notes = str(body.get("notes", "")).strip()

    records = _load_results()
    if idx < 0 or idx >= len(records):
        return JSONResponse({"ok": False, "error": "Invalid record index"}, status_code=400)

    records[idx]["human_rating"] = rating
    records[idx]["notes"] = notes
    _save_results(records)
    return JSONResponse({"ok": True, "index": idx, "human_rating": rating, "notes": notes})


async def api_direct(request: Request) -> JSONResponse:
    body = await request.json()
    idea = str(body.get("idea", "")).strip()
    language_code = str(body.get("language_code", "hi-IN")).strip()
    style = str(body.get("style", "Audio Drama")).strip()
    default_speaker = str(body.get("speaker") or DEFAULT_VOICE_BY_LANG.get(language_code, "roopa_hi_companion"))
    model = str(body.get("model") or "").strip() or None

    res = direct_script(
        idea=idea,
        language_code=language_code,
        style=style,
        default_speaker=default_speaker,
        model=model,
    )
    return JSONResponse(res)


async def api_prism_suggest_tag(request: Request) -> JSONResponse:
    body = await request.json()
    text = str(body.get("text", "")).strip()
    return JSONResponse(suggest_emotion_tag(text))


async def api_prism_judge_take(request: Request) -> JSONResponse:
    body = await request.json()
    expected_text = str(body.get("expected_text", "")).strip()
    transcript = str(body.get("transcript", "")).strip()
    return JSONResponse(judge_tts_take(expected_text, transcript))


async def api_voice_agent_pitch(request: Request) -> JSONResponse:
    body = await request.json()
    message = str(body.get("message", "")).strip()
    user_name = str(body.get("user_name", "creator")).strip()
    res = await run_pitch_agent_turn(user_message=message, user_name=user_name)
    return JSONResponse(res)


async def api_translate(request: Request) -> JSONResponse:
    body = await request.json()
    text = str(body.get("text", "")).strip()
    source_lang = str(body.get("source_language_code", "hi-IN")).strip()
    target_lang = str(body.get("target_language_code", "bn-IN")).strip()
    res = translate_scene_text(text=text, source_language_code=source_lang, target_language_code=target_lang)
    res["suggested_speaker"] = DEFAULT_VOICE_BY_LANG.get(target_lang, "roopa_hi_companion")
    return JSONResponse(res)


async def api_shield(request: Request) -> JSONResponse:
    body = await request.json()
    text = str(body.get("text", ""))
    max_chars = int(body.get("max_chars", MAX_TTS_CHARS))
    return JSONResponse(shield_text(text, max_chars=max_chars))


async def api_dictate(request: Request) -> JSONResponse:
    form = await request.form()
    upload = form.get("file")
    language_code = str(form.get("language_code", "hi-IN")).strip()
    if upload is None or not hasattr(upload, "read"):
        return JSONResponse({"ok": False, "error": "No audio file uploaded."}, status_code=400)
    raw = await upload.read()
    filename = getattr(upload, "filename", "brief.wav") or "brief.wav"
    res = dictate_audio_bytes(raw, filename=filename, language_code=language_code)
    return JSONResponse(res)


async def api_import_doc(request: Request) -> JSONResponse:
    form = await request.form()
    upload = form.get("file")
    language_code = str(form.get("language_code", "hi-IN")).strip()
    if upload is None or not hasattr(upload, "read"):
        return JSONResponse({"ok": False, "error": "No document uploaded."}, status_code=400)
    raw = await upload.read()
    filename = getattr(upload, "filename", "script.pdf") or "script.pdf"
    res = parse_script_document(raw, filename=filename, language_code=language_code)
    return JSONResponse(res)


async def api_synthesize(request: Request) -> JSONResponse:
    body = await request.json()
    raw_text = str(body.get("text", "")).strip()
    language_code = str(body.get("language_code", "hi-IN")).strip()
    speaker = str(body.get("speaker", "roopa_hi_companion")).strip()
    pace = float(body.get("pace", 1.0))
    pitch = float(body.get("pitch", 0.0))
    loudness = float(body.get("loudness", 1.0))
    run_qa = bool(body.get("run_qa", True))
    use_shield = bool(body.get("use_shield", True))
    scene_num = int(body.get("scene", 1))

    shield_info = shield_text(raw_text, max_chars=MAX_TTS_CHARS) if use_shield else None
    text = shield_info["shielded"] if shield_info else raw_text

    TMP_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"studio_scene_{scene_num}_{os.urandom(3).hex()}.wav"
    out_path = str(TMP_AUDIO_DIR / filename)

    tts = synthesize_clip(
        text=text,
        language_code=language_code,
        speaker=speaker,
        pace=pace,
        pitch=pitch,
        loudness=loudness,
        out_path=out_path,
    )
    qa = None
    acoustics = None
    audio_url = None

    if tts.get("ok"):
        audio_url = f"/api/audio/tmp/{filename}"
        acoustics = analyze_wav(tts["out_path"], char_count=int(tts.get("char_count", len(text))))
        if run_qa:
            qa = check_audio(wav_path=tts["out_path"], original_text=text, language_code=language_code)

    return JSONResponse(
        {
            "tts": tts,
            "qa": qa,
            "acoustics": acoustics,
            "shield": shield_info,
            "audio_url": audio_url,
        }
    )


async def api_audio_bench(request: Request) -> FileResponse | JSONResponse:
    name = Path(request.path_params["name"]).name
    path = BENCH_AUDIO_DIR / name
    if not path.exists():
        return JSONResponse({"error": "Not found"}, status_code=404)
    return FileResponse(path, media_type="audio/wav")


async def api_audio_tmp(request: Request) -> FileResponse | JSONResponse:
    name = Path(request.path_params["name"]).name
    path = TMP_AUDIO_DIR / name
    if not path.exists():
        return JSONResponse({"error": "Not found"}, status_code=404)
    return FileResponse(path, media_type="audio/wav")


async def api_report(_: Request) -> JSONResponse:
    try:
        md = generate_feedback_report(RESULTS_JSON_PATH, FEEDBACK_REPORT_PATH)
        return JSONResponse({"ok": True, "markdown": md})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)


async def api_report_download(_: Request) -> PlainTextResponse:
    md = generate_feedback_report(RESULTS_JSON_PATH, FEEDBACK_REPORT_PATH)
    return PlainTextResponse(
        md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="FEEDBACK_REPORT.md"'},
    )


routes = [
    Route("/", index),
    Route("/api/meta", api_meta),
    Route("/api/results", api_results),
    Route("/api/rate", api_rate, methods=["POST"]),
    Route("/api/direct", api_direct, methods=["POST"]),
    Route("/api/prism/suggest-tag", api_prism_suggest_tag, methods=["POST"]),
    Route("/api/prism/judge-take", api_prism_judge_take, methods=["POST"]),
    Route("/api/voice-agent/pitch", api_voice_agent_pitch, methods=["POST"]),
    Route("/api/translate", api_translate, methods=["POST"]),
    Route("/api/shield", api_shield, methods=["POST"]),
    Route("/api/dictate", api_dictate, methods=["POST"]),
    Route("/api/import-doc", api_import_doc, methods=["POST"]),
    Route("/api/synthesize", api_synthesize, methods=["POST"]),
    Route("/api/report", api_report, methods=["POST"]),
    Route("/api/report/download", api_report_download),
    Route("/api/audio/bench/{name}", api_audio_bench),
    Route("/api/audio/tmp/{name}", api_audio_tmp),
]

app = Starlette(routes=routes)


if __name__ == "__main__":
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(app, host=host, port=port, log_level="info")

