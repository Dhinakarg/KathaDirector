"""KathaDirector — Expressive Audio Studio & TTS Lab.

3-tab Streamlit application built for the Sarvam Year-End Hackathon
(Beta Testers track).
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from benchmarks.export_report import generate_feedback_report
from director import (
    ALLOWED_EMOTION_TAGS,
    ALLOWED_SOUND_TAGS,
    DEFAULT_VOICE_BY_LANG,
    MAX_LINE_CHARS,
    direct_script,
)
from qa_checker import check_audio
from tts_client import (
    ALL_VOICE_IDS,
    LANGUAGE_OPTIONS,
    MAX_TTS_CHARS,
    stitch_clips,
    synthesize_clip,
)

PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")

RESULTS_JSON_PATH = PROJECT_ROOT / "benchmarks" / "results.json"
STUDIO_AUDIO_DIR = PROJECT_ROOT / "tmp_audio"

st.set_page_config(
    page_title="KathaDirector — Expressive Audio Studio & TTS Lab",
    page_icon="🎙️",
    layout="wide",
)


def load_benchmark_results() -> list[dict[str, Any]]:
    if not RESULTS_JSON_PATH.exists():
        return []
    try:
        with RESULTS_JSON_PATH.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception as exc:
        st.error(f"Could not read benchmarks/results.json: {exc}")
        return []


def build_markdown_report(records: list[dict[str, Any]]) -> str:
    total = len(records)
    passed = sum(1 for r in records if r.get("ok"))
    failed = total - passed
    warnings_count = sum(1 for r in records if r.get("warnings"))
    leaks_count = sum(1 for r in records if r.get("tag_leak_detected"))
    latencies = [r.get("latency_ms", 0) for r in records if r.get("ok") and r.get("latency_ms", 0) > 0]
    avg_latency = int(sum(latencies) / len(latencies)) if latencies else 0
    overlaps = [r.get("word_overlap_ratio", 0.0) for r in records if r.get("ok") and not r.get("qa_error")]
    avg_overlap = round(sum(overlaps) / len(overlaps), 3) if overlaps else 0.0
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    issue_rows: list[str] = []
    for r in records:
        if not r.get("ok") or r.get("tag_leak_detected") or r.get("warnings"):
            warn_text = "; ".join(str(w) for w in (r.get("warnings") or [])) or "-"
            observed = []
            if not r.get("ok"):
                observed.append(f"Error: {r.get('error')}")
            if r.get("tag_leak_detected"):
                observed.append(f"Tag leak: {', '.join(r.get('leaked_tags') or [])}")
            if warn_text != "-":
                observed.append(f"Warnings: {warn_text}")
            obs_str = " | ".join(observed) or "OK"
            req_id = r.get("request_id") or "N/A"
            expected = str(r.get("expected_behavior") or "").replace("|", "/")
            obs_str = obs_str.replace("|", "/")
            issue_rows.append(
                f"| `{r.get('id')}` (take {r.get('take', 1)}) | {r.get('category')} | "
                f"`{r.get('speaker')}` | `{r.get('language_code')}` | `{req_id}` | "
                f"{warn_text.replace('|', '/')} | {obs_str} vs {expected} |"
            )

    issues_table = (
        "\n".join(issue_rows)
        if issue_rows
        else "| _No failures, leaks, or warnings recorded in current dataset._ | - | - | - | - | - | - |"
    )

    regional_rows: list[str] = []
    for r in records:
        if r.get("language_code") in ("od-IN", "ml-IN"):
            regional_rows.append(
                f"- **{r.get('id')}** (`{r.get('language_code')}` with `{r.get('speaker')}`): "
                f"ok=`{r.get('ok')}`, request_id=`{r.get('request_id') or 'N/A'}`, "
                f"warnings=`{r.get('warnings') or []}`, transcript=`{r.get('transcript') or ''}`"
            )
    regional_notes = (
        "\n".join(regional_rows)
        if regional_rows
        else "- _Run the `regional_fallback` prompts to populate Odia (`od-IN`) and Malayalam (`ml-IN`) observations._"
    )

    return f"""# KathaDirector — Beta Tester Feedback Report

**Generated:** {generated_at}  
**Model Evaluated:** Sarvam's latest TTS model (with Sarvam 105B director & Saaras STT QA)

## 1. Environment

- **Project:** KathaDirector (Sarvam Year-End Hackathon — Beta Testers Track)
- **SDK Version:** `sarvamai==0.1.54a1`
- **Client Timeout:** `90` seconds
- **Character Limit Enforced:** `<= 500` characters per TTS request

## 2. Summary Metrics

| Metric | Value |
| --- | --- |
| Total takes evaluated | {total} |
| Successful TTS calls | {passed} |
| Failed TTS calls | {failed} |
| Takes with API warnings | {warnings_count} |
| Takes with STT tag leakage | {leaks_count} |
| Average TTS latency (ms) | {avg_latency} |
| Average Saaras word overlap | {avg_overlap} |

## 3. Top Reproducible Issues

| ID | Category | Speaker | Language | `request_id` | Warnings | Observed vs Expected |
| --- | --- | --- | --- | --- | --- | --- |
{issues_table}

## 4. Regional Voice Fallback Observations (Odia / Malayalam)

{regional_notes}

## 5. Feature Suggestions

- Return structured warning codes (e.g., `UNSUPPORTED_TAG`, `VOICE_LANG_FALLBACK`) alongside human-readable messages.
- Improve consistency of low-frequency sound tags (`[CRY]`, `[COUGH]`) and sustained `<whisper>` prosody on 300–450 character passages.
- Publish dedicated native voices for Odia (`od-IN`) and Malayalam (`ml-IN`) to reduce cross-lingual fallback artifacts.
"""


def render_header() -> None:
    st.title("🎙️ KathaDirector — Expressive Audio Studio & TTS Lab")
    st.caption(
        "Expressive AI Audio Drama & Ad Studio plus automated stress-testing harness "
        "powered by Sarvam 105B, Sarvam's latest TTS model, and Saaras STT."
    )
    if not os.getenv("SARVAM_API_KEY"):
        st.warning(
            "`SARVAM_API_KEY` is not set. Add it to `.env` to run live generation and QA checks. "
            "You can still browse the Stress-Test Gallery and Export Report tabs offline."
        )


def render_studio_tab() -> None:
    st.subheader("Audio Studio")
    st.write(
        "Write a raw story beat or ad brief, let **Sarvam 105B** convert it into native-script "
        "expressive lines, fine-tune the tags, and synthesize with **Sarvam's latest TTS model**."
    )

    col_left, col_right = st.columns([2, 1])
    with col_left:
        idea = st.text_area(
            "Raw story or ad idea",
            height=130,
            placeholder=(
                "Example: A late-night suspense audio drama in Hindi where a detective hears "
                "footsteps outside an old bungalow in Shimla and whispers a warning."
            ),
        )
    with col_right:
        lang_label = st.selectbox("Target language", list(LANGUAGE_OPTIONS.keys()), index=0)
        language_code = LANGUAGE_OPTIONS[lang_label]
        style = st.selectbox("Format / style", ["Audio Drama", "Radio Ad", "Story Narration", "Companion Chat"])
        default_voice = DEFAULT_VOICE_BY_LANG.get(language_code, ALL_VOICE_IDS[0])
        default_idx = ALL_VOICE_IDS.index(default_voice) if default_voice in ALL_VOICE_IDS else 0
        preferred_speaker = st.selectbox("Preferred speaker", ALL_VOICE_IDS, index=default_idx)

    with st.expander("Allowed expressive tags (12 total)"):
        st.markdown(
            f"**Emotion tags:** `{'`, `'.join(ALLOWED_EMOTION_TAGS)}`  \n"
            f"**Sound tags:** `{'`, `'.join(ALLOWED_SOUND_TAGS)}`  \n"
            f"Each directed line is kept `<= {MAX_LINE_CHARS}` characters (hard API limit: `{MAX_TTS_CHARS}`)."
        )

    c1, c2 = st.columns([1, 4])
    with c1:
        if st.button("Direct with Sarvam 105B", type="primary", use_container_width=True):
            with st.spinner("Directing script with Sarvam 105B..."):
                result = direct_script(
                    idea=idea,
                    language_code=language_code,
                    style=style,
                    default_speaker=preferred_speaker,
                )
            st.session_state["studio_scenes"] = result["scenes"]
            st.session_state["studio_clips"] = {}
            if result.get("used_fallback"):
                st.info(
                    "Used deterministic fallback chunker because Sarvam 105B was unavailable "
                    f"or returned invalid JSON ({result.get('error')})."
                )
            elif result.get("error"):
                st.error(result["error"])
            else:
                st.success(f"Directed {len(result['scenes'])} scene(s) with Sarvam 105B.")

    scenes: list[dict[str, Any]] = st.session_state.get("studio_scenes", [])
    if not scenes:
        st.info("Click **Direct with Sarvam 105B** above to generate editable tagged scenes.")
        return

    st.divider()
    st.markdown("### Edit Directed Scenes & Prosody")

    synth_col1, synth_col2, synth_col3, synth_col4 = st.columns(4)
    with synth_col1:
        pace = st.slider("Pace", 0.5, 2.0, 1.0, 0.05)
    with synth_col2:
        pitch = st.slider("Pitch", -0.5, 0.5, 0.0, 0.05)
    with synth_col3:
        loudness = st.slider("Loudness", 0.5, 2.0, 1.0, 0.05)
    with synth_col4:
        run_qa = st.checkbox("Run Saaras QA after TTS", value=True)

    edited_scenes: list[dict[str, Any]] = []
    for idx, scene in enumerate(scenes):
        with st.container(border=True):
            sc_head, sc_spk, sc_lang = st.columns([2, 2, 1])
            with sc_head:
                st.markdown(f"**Scene {idx + 1}**")
                if scene.get("direction_note"):
                    st.caption(scene["direction_note"])
            with sc_spk:
                spk = scene.get("speaker", preferred_speaker)
                spk_idx = ALL_VOICE_IDS.index(spk) if spk in ALL_VOICE_IDS else 0
                selected_spk = st.selectbox(
                    "Speaker",
                    ALL_VOICE_IDS,
                    index=spk_idx,
                    key=f"scene_spk_{idx}",
                )
            with sc_lang:
                lang_val = scene.get("language_code", language_code)
                lang_codes = list(LANGUAGE_OPTIONS.values())
                l_idx = lang_codes.index(lang_val) if lang_val in lang_codes else 0
                selected_lang = st.selectbox(
                    "Language",
                    lang_codes,
                    index=l_idx,
                    key=f"scene_lang_{idx}",
                )

            edited_text = st.text_area(
                "Tagged script",
                value=scene.get("text", ""),
                height=85,
                key=f"scene_text_{idx}",
            )
            char_len = len(edited_text)
            if char_len > MAX_TTS_CHARS:
                st.error(f"Character count: {char_len}/{MAX_TTS_CHARS} — shorten before synthesizing.")
            else:
                st.caption(f"Character count: {char_len}/{MAX_TTS_CHARS}")

            edited_scenes.append(
                {
                    "scene": idx + 1,
                    "speaker": selected_spk,
                    "language_code": selected_lang,
                    "text": edited_text,
                    "direction_note": scene.get("direction_note", ""),
                }
            )

    if st.button("Synthesize All Scenes", type="primary"):
        STUDIO_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
        clips: dict[int, dict[str, Any]] = {}
        progress = st.progress(0.0, text="Synthesizing with Sarvam's latest TTS model...")
        total_scenes = len(edited_scenes)

        for idx, scene in enumerate(edited_scenes):
            out_wav = STUDIO_AUDIO_DIR / f"studio_scene_{idx + 1}.wav"
            tts_res = synthesize_clip(
                text=scene["text"],
                language_code=scene["language_code"],
                speaker=scene["speaker"],
                pace=pace,
                pitch=pitch,
                loudness=loudness,
                out_path=str(out_wav),
            )
            qa_res = None
            if tts_res.get("ok") and run_qa:
                qa_res = check_audio(
                    wav_path=tts_res["out_path"],
                    original_text=scene["text"],
                    language_code=scene["language_code"],
                )
            clips[idx] = {"scene": scene, "tts": tts_res, "qa": qa_res}
            progress.progress((idx + 1) / total_scenes, text=f"Completed scene {idx + 1}/{total_scenes}")

        st.session_state["studio_scenes"] = edited_scenes
        st.session_state["studio_clips"] = clips
        st.success("Synthesis complete.")

    clips = st.session_state.get("studio_clips", {})
    if clips:
        st.divider()
        st.markdown("### Generated Clips & Saaras QA")
        wav_paths: list[str] = []

        for idx in sorted(clips.keys()):
            entry = clips[idx]
            tts = entry["tts"]
            qa = entry["qa"]
            with st.container(border=True):
                st.markdown(f"**Scene {idx + 1}** — `{entry['scene']['speaker']}` (`{entry['scene']['language_code']}`)")
                if tts.get("ok") and Path(tts["out_path"]).exists():
                    wav_paths.append(tts["out_path"])
                    st.audio(tts["out_path"], format="audio/wav")
                else:
                    st.error(tts.get("error") or "Synthesis failed.")

                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Latency", f"{tts.get('latency_ms', 0)} ms")
                m2.metric("Chars", tts.get("char_count", 0))
                m3.metric("Warnings", len(tts.get("warnings") or []))
                m4.metric("Request ID", (tts.get("request_id") or "N/A")[:18])

                if tts.get("request_id"):
                    st.caption(f"Full `request_id`: `{tts['request_id']}`")
                if tts.get("warnings"):
                    st.warning(f"Warnings: {tts['warnings']}")

                if qa:
                    if qa.get("error"):
                        st.caption(f"Saaras QA error: {qa['error']}")
                    else:
                        if qa.get("tag_leak_detected"):
                            st.error(f"Tag leak detected: {qa.get('leaked_tags')}")
                        else:
                            st.success(f"No tag leakage detected · Word overlap: {qa.get('word_overlap_ratio', 0.0)}")
                        st.caption(f"Saaras transcript: {qa.get('transcript') or '(empty)'}")

        if len(wav_paths) > 1:
            master_path = str(STUDIO_AUDIO_DIR / "studio_master.wav")
            stitched = stitch_clips(wav_paths, master_path)
            if stitched:
                st.markdown("#### Master Stitched Track")
                st.audio(stitched, format="audio/wav")
            else:
                st.caption(
                    "Individual clips are shown above (install `pydub` + `ffmpeg` to enable stitched master playback)."
                )


def render_gallery_tab() -> None:
    st.subheader("Stress-Test Gallery")
    records = load_benchmark_results()

    if not records:
        st.info(
            "No benchmark results found yet (`benchmarks/results.json`). "
            "Run `python benchmarks/run_benchmarks.py --limit 3` to generate your first test clips."
        )
        return

    df = pd.DataFrame(records)
    categories = sorted(df["category"].dropna().unique().tolist()) if "category" in df else []
    languages = sorted(df["language_code"].dropna().unique().tolist()) if "language_code" in df else []

    f1, f2, f3 = st.columns(3)
    with f1:
        selected_cats = st.multiselect("Filter by category", categories, default=categories)
    with f2:
        selected_langs = st.multiselect("Filter by language", languages, default=languages)
    with f3:
        status_filter = st.selectbox(
            "Filter by status",
            ["All", "Tag leak detected", "Has warnings", "Failed (TTS error)", "Clean pass"],
        )

    filtered = [
        r
        for r in records
        if (not selected_cats or r.get("category") in selected_cats)
        and (not selected_langs or r.get("language_code") in selected_langs)
    ]

    if status_filter == "Tag leak detected":
        filtered = [r for r in filtered if r.get("tag_leak_detected")]
    elif status_filter == "Has warnings":
        filtered = [r for r in filtered if r.get("warnings")]
    elif status_filter == "Failed (TTS error)":
        filtered = [r for r in filtered if not r.get("ok")]
    elif status_filter == "Clean pass":
        filtered = [
            r for r in filtered if r.get("ok") and not r.get("tag_leak_detected") and not r.get("warnings")
        ]

    # Top-level metrics
    total = len(filtered)
    ok_count = sum(1 for r in filtered if r.get("ok"))
    leak_count = sum(1 for r in filtered if r.get("tag_leak_detected"))
    warn_count = sum(1 for r in filtered if r.get("warnings"))
    lats = [r.get("latency_ms", 0) for r in filtered if r.get("ok") and r.get("latency_ms", 0) > 0]
    avg_lat = int(sum(lats) / len(lats)) if lats else 0

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Filtered takes", total)
    m2.metric("TTS OK", ok_count)
    m3.metric("Tag leaks", leak_count)
    m4.metric("Avg latency", f"{avg_lat} ms")

    if not filtered:
        st.warning("No benchmark clips match the selected filters.")
        return

    # Display side-by-side in 2 columns
    for i in range(0, len(filtered), 2):
        cols = st.columns(2)
        for col, r in zip(cols, filtered[i : i + 2]):
            with col:
                with st.container(border=True):
                    badge = "🚨 LEAK" if r.get("tag_leak_detected") else ("⚠️ WARN" if r.get("warnings") else ("✅ OK" if r.get("ok") else "❌ ERR"))
                    st.markdown(f"**{r.get('id')}** (take {r.get('take', 1)}) · {badge}")
                    st.caption(
                        f"Category: `{r.get('category')}` | Lang: `{r.get('language_code')}` | "
                        f"Speaker: `{r.get('speaker')}` | Latency: `{r.get('latency_ms', 0)} ms`"
                    )
                    audio_rel = r.get("audio_path") or ""
                    audio_abs = PROJECT_ROOT / audio_rel if audio_rel else None
                    if audio_abs and audio_abs.exists():
                        st.audio(str(audio_abs), format="audio/wav")
                    else:
                        st.caption("Audio clip not found on disk.")

                    st.markdown(f"**Prompt:** {r.get('text', '')}")
                    if r.get("transcript"):
                        st.markdown(f"**Saaras transcript:** {r.get('transcript')}")
                    if r.get("leaked_tags"):
                        st.error(f"Leaked tags: {r.get('leaked_tags')}")
                    if r.get("warnings"):
                        st.warning(f"Warnings: {r.get('warnings')}")
                    if r.get("error"):
                        st.error(f"TTS error: {r.get('error')}")
                    st.caption(
                        f"`request_id`: `{r.get('request_id') or 'N/A'}` | "
                        f"Word overlap: `{r.get('word_overlap_ratio', 0.0)}`"
                    )


def render_export_tab() -> None:
    st.subheader("Export Beta Tester Report")
    records = load_benchmark_results()

    if not records:
        st.info(
            "No benchmark results found yet (`benchmarks/results.json`). "
            "You can still download a starter `FEEDBACK_REPORT.md` template below."
        )
        md_report = build_markdown_report(records)
    else:
        if st.button("Generate Latest Feedback Report", type="primary"):
            md_report = generate_feedback_report(RESULTS_JSON_PATH, PROJECT_ROOT / "FEEDBACK_REPORT.md")
            st.session_state["generated_report_md"] = md_report
            st.success("Updated `FEEDBACK_REPORT.md` from `benchmarks/results.json`.")
        md_report = st.session_state.get("generated_report_md") or generate_feedback_report(
            RESULTS_JSON_PATH, PROJECT_ROOT / "FEEDBACK_REPORT.md"
        )

    csv_data = pd.DataFrame(records).to_csv(index=False) if records else ""

    dl1, dl2 = st.columns(2)
    with dl1:
        st.download_button(
            label="⬇️ Download FEEDBACK_REPORT.md",
            data=md_report,
            file_name="FEEDBACK_REPORT.md",
            mime="text/markdown",
            use_container_width=True,
        )
    with dl2:
        st.download_button(
            label="⬇️ Download results.csv",
            data=csv_data,
            file_name="results.csv",
            mime="text/csv",
            disabled=not bool(records),
            use_container_width=True,
        )

    st.divider()
    st.markdown("### Report Preview")
    st.markdown(md_report)


def main() -> None:
    render_header()
    tab_studio, tab_gallery, tab_export = st.tabs(
        ["🎭 Audio Studio", "🧪 Stress-Test Gallery", "📄 Export Report"]
    )
    with tab_studio:
        render_studio_tab()
    with tab_gallery:
        render_gallery_tab()
    with tab_export:
        render_export_tab()


if __name__ == "__main__":
    main()

