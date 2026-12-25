"""KathaDirector — Expressive Audio Studio & TTS Lab.

Dark-mode studio Streamlit application built for the Sarvam Year-End Hackathon
(Beta Testers track).
"""

from __future__ import annotations

import html
import json
import os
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

EXAMPLE_PROMPTS: dict[str, tuple[str, str, str]] = {
    "Hindi Suspense": (
        "hi-IN",
        "Audio Drama",
        "शिमला के एक पुराने बंगले में रात के 2 बजे एक जासूस को बाहर किसी के कदमों की आवाज़ सुनाई देती है। "
        "वह फुसफुसाकर अपने साथी को चेतावनी देता है और फिर अचानक डर से चौंक जाता है।",
    ),
    "Hinglish Ad": (
        "hi-IN",
        "Radio Ad",
        "एक तेज़ डिलीवरी ऐप के लिए मज़ेदार 2-लाइन का रेडियो ऐड लिखो जहाँ ऑर्डर सिर्फ़ 10 मिनट में घर पहुँचता है, "
        "और शुरुआत खुश अंदाज़ में हो।",
    ),
    "Late-Night Whisper": (
        "en-IN",
        "Story Narration",
        "Write an atmospheric late-night story opening set at a quiet coastal train station in the rain, "
        "spoken softly in a whispered, nostalgic tone with a subtle sigh.",
    ),
}

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
}
.stApp {
    background: radial-gradient(circle at 12% 0%, rgba(245, 158, 11, 0.08), transparent 34%),
                radial-gradient(circle at 88% 8%, rgba(99, 102, 241, 0.09), transparent 38%),
                #0B0F19;
}
.block-container {
    max-width: 1280px;
    padding-top: 1.6rem;
    padding-bottom: 3rem;
}
code, .mono {
    font-family: 'JetBrains Mono', monospace;
}

/* Hide default Streamlit chrome */
#MainMenu, footer, header[data-testid="stHeader"] {
    visibility: hidden;
    height: 0;
}

/* Hero header */
.kd-hero {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 1rem;
    padding: 1.25rem 1.5rem;
    border-radius: 16px;
    background: linear-gradient(135deg, rgba(19, 26, 43, 0.92), rgba(15, 23, 42, 0.88));
    border: 1px solid rgba(148, 163, 184, 0.16);
    margin-bottom: 1.15rem;
    flex-wrap: wrap;
}
.kd-brand {
    display: flex;
    align-items: center;
    gap: 0.9rem;
}
.kd-logo {
    width: 46px;
    height: 46px;
    border-radius: 12px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: linear-gradient(135deg, #F59E0B, #EA580C);
    font-size: 1.35rem;
    box-shadow: 0 8px 24px rgba(245, 158, 11, 0.25);
}
.kd-title {
    font-size: 1.45rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: #F8FAFC;
    margin: 0;
    line-height: 1.2;
}
.kd-subtitle {
    font-size: 0.86rem;
    color: #94A3B8;
    margin: 0.2rem 0 0 0;
}
.kd-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
}
.kd-pill {
    font-size: 0.74rem;
    font-weight: 600;
    padding: 0.32rem 0.72rem;
    border-radius: 999px;
    border: 1px solid rgba(148, 163, 184, 0.22);
    background: rgba(15, 23, 42, 0.85);
    color: #CBD5E1;
    white-space: nowrap;
}
.kd-pill-ok {
    border-color: rgba(16, 185, 129, 0.38);
    background: rgba(16, 185, 129, 0.12);
    color: #6EE7B7;
}
.kd-pill-warn {
    border-color: rgba(245, 158, 11, 0.42);
    background: rgba(245, 158, 11, 0.12);
    color: #FCD34D;
}
.kd-pill-err {
    border-color: rgba(244, 63, 94, 0.42);
    background: rgba(244, 63, 94, 0.12);
    color: #FDA4AF;
}
.kd-pill-accent {
    border-color: rgba(99, 102, 241, 0.42);
    background: rgba(99, 102, 241, 0.14);
    color: #C7D2FE;
}

/* Tabs */
.stTabs [data-baseweb="tab-list"] {
    gap: 0.4rem;
    background: rgba(19, 26, 43, 0.75);
    padding: 0.35rem;
    border-radius: 12px;
    border: 1px solid rgba(148, 163, 184, 0.14);
    margin-bottom: 1.1rem;
}
.stTabs [data-baseweb="tab"] {
    height: 40px;
    padding: 0 1.15rem;
    border-radius: 9px;
    color: #94A3B8;
    font-weight: 600;
    font-size: 0.88rem;
}
.stTabs [aria-selected="true"] {
    background: linear-gradient(135deg, rgba(245, 158, 11, 0.2), rgba(234, 88, 12, 0.18)) !important;
    color: #FCD34D !important;
    border: 1px solid rgba(245, 158, 11, 0.35) !important;
}
.stTabs [data-baseweb="tab-highlight"] {
    display: none;
}

/* KPI Strip */
.kd-kpi-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.8rem;
    margin: 0.5rem 0 1.15rem 0;
}
.kd-kpi {
    background: rgba(19, 26, 43, 0.85);
    border: 1px solid rgba(148, 163, 184, 0.14);
    border-radius: 14px;
    padding: 0.9rem 1.05rem;
}
.kd-kpi-label {
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #94A3B8;
    font-weight: 600;
}
.kd-kpi-value {
    font-size: 1.55rem;
    font-weight: 700;
    color: #F8FAFC;
    margin-top: 0.2rem;
    letter-spacing: -0.02em;
}
.kd-kpi-sub {
    font-size: 0.74rem;
    color: #64748B;
    margin-top: 0.15rem;
}

/* Tag palette */
.kd-tag-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem;
    margin-top: 0.35rem;
    margin-bottom: 0.65rem;
}
.kd-tag-emo {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.72rem;
    padding: 0.2rem 0.5rem;
    border-radius: 6px;
    background: rgba(99, 102, 241, 0.16);
    color: #C7D2FE;
    border: 1px solid rgba(99, 102, 241, 0.3);
}
.kd-tag-sfx {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.72rem;
    padding: 0.2rem 0.5rem;
    border-radius: 6px;
    background: rgba(245, 158, 11, 0.14);
    color: #FDE68A;
    border: 1px solid rgba(245, 158, 11, 0.3);
}

/* Studio / Gallery cards */
[data-testid="stVerticalBlockBorderWrapper"] {
    background: rgba(19, 26, 43, 0.72);
    border: 1px solid rgba(148, 163, 184, 0.15) !important;
    border-radius: 14px !important;
    padding: 0.9rem 1rem !important;
}
.kd-card-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    margin-bottom: 0.35rem;
}
.kd-card-title {
    font-weight: 700;
    font-size: 0.96rem;
    color: #F8FAFC;
}
.kd-card-meta {
    font-size: 0.76rem;
    color: #94A3B8;
    margin-bottom: 0.6rem;
}
.kd-diff-box {
    background: rgba(11, 15, 25, 0.75);
    border: 1px solid rgba(148, 163, 184, 0.12);
    border-radius: 10px;
    padding: 0.65rem 0.8rem;
    margin: 0.45rem 0;
    font-size: 0.84rem;
    line-height: 1.48;
    color: #E2E8F0;
}
.kd-diff-label {
    font-size: 0.68rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #64748B;
    font-weight: 700;
    margin-bottom: 0.2rem;
}
.kd-charbar {
    height: 4px;
    border-radius: 999px;
    background: rgba(148, 163, 184, 0.16);
    overflow: hidden;
    margin: 0.25rem 0 0.35rem 0;
}
.kd-charbar-fill {
    height: 100%;
    border-radius: 999px;
}

/* Primary buttons */
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {
    background: linear-gradient(135deg, #F59E0B, #EA580C);
    border: none;
    color: #0B0F19;
    font-weight: 700;
    border-radius: 10px;
    box-shadow: 0 6px 18px rgba(245, 158, 11, 0.22);
}
.stButton > button, .stDownloadButton > button {
    border-radius: 10px;
    border: 1px solid rgba(148, 163, 184, 0.22);
    font-weight: 600;
}

/* Report container */
.kd-report-shell {
    background: rgba(19, 26, 43, 0.72);
    border: 1px solid rgba(148, 163, 184, 0.16);
    border-radius: 14px;
    padding: 1.35rem 1.5rem;
}

/* Audio player spacing */
audio {
    width: 100%;
    height: 36px;
    margin-bottom: 0.35rem;
}

/* Responsive KPIs */
@media (max-width: 900px) {
    .kd-kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
"""

st.set_page_config(
    page_title="KathaDirector — Expressive Audio Studio & TTS Lab",
    page_icon="🎙️",
    layout="wide",
    initial_sidebar_state="collapsed",
)
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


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


def save_benchmark_results(records: list[dict[str, Any]]) -> None:
    RESULTS_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_JSON_PATH.write_text(
        json.dumps(records, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def render_kpi_strip(items: list[tuple[str, str, str]]) -> None:
    cards = "".join(
        f'<div class="kd-kpi">'
        f'<div class="kd-kpi-label">{html.escape(label)}</div>'
        f'<div class="kd-kpi-value">{html.escape(value)}</div>'
        f'<div class="kd-kpi-sub">{html.escape(sub)}</div>'
        f"</div>"
        for label, value, sub in items
    )
    st.markdown(f'<div class="kd-kpi-grid">{cards}</div>', unsafe_allow_html=True)


def render_header(records: list[dict[str, Any]]) -> None:
    has_key = bool(os.getenv("SARVAM_API_KEY"))
    key_pill = (
        '<span class="kd-pill kd-pill-ok">● API Connected</span>'
        if has_key
        else '<span class="kd-pill kd-pill-warn">● Offline Mode (No Key)</span>'
    )
    total = len(records)
    warns = sum(1 for r in records if r.get("warnings"))
    warn_pill = (
        f'<span class="kd-pill kd-pill-warn">{warns} API Warnings</span>'
        if warns
        else '<span class="kd-pill">0 API Warnings</span>'
    )
    st.markdown(
        f"""
        <div class="kd-hero">
            <div class="kd-brand">
                <div class="kd-logo">🎙️</div>
                <div>
                    <p class="kd-title">KathaDirector</p>
                    <p class="kd-subtitle">
                        Expressive AI Audio Drama Studio &amp; Automated TTS QA Lab ·
                        Sarvam 105B + Sarvam's latest TTS model + Saaras STT
                    </p>
                </div>
            </div>
            <div class="kd-pills">
                {key_pill}
                <span class="kd-pill kd-pill-accent">{total} Benchmark Takes</span>
                {warn_pill}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_studio_tab() -> None:
    left, right = st.columns([1.65, 1.0], gap="large")

    with left:
        with st.container(border=True):
            st.markdown("#### 1 · Script Brief")
            st.caption("Pick a quick starter or write your own story beat / ad brief.")

            ex_cols = st.columns(len(EXAMPLE_PROMPTS))
            for col, (label, (ex_lang, ex_style, ex_text)) in zip(ex_cols, EXAMPLE_PROMPTS.items()):
                with col:
                    if st.button(f"✨ {label}", use_container_width=True, key=f"ex_{label}"):
                        st.session_state["studio_idea"] = ex_text
                        st.session_state["studio_lang_code"] = ex_lang
                        st.session_state["studio_style"] = ex_style

            idea = st.text_area(
                "Raw story or ad idea",
                key="studio_idea",
                height=135,
                label_visibility="collapsed",
                placeholder=(
                    "Example: A late-night suspense audio drama in Hindi where a detective hears "
                    "footsteps outside an old bungalow in Shimla and whispers a warning."
                ),
            )

            lang_codes = list(LANGUAGE_OPTIONS.values())
            lang_labels = list(LANGUAGE_OPTIONS.keys())
            cur_lang_code = st.session_state.get("studio_lang_code", "hi-IN")
            cur_lang_idx = lang_codes.index(cur_lang_code) if cur_lang_code in lang_codes else 0

            style_options = ["Audio Drama", "Radio Ad", "Story Narration", "Companion Chat"]
            cur_style = st.session_state.get("studio_style", "Audio Drama")
            cur_style_idx = style_options.index(cur_style) if cur_style in style_options else 0

            c_lang, c_style, c_spk = st.columns(3)
            with c_lang:
                lang_label = st.selectbox("Language", lang_labels, index=cur_lang_idx)
                language_code = LANGUAGE_OPTIONS[lang_label]
            with c_style:
                style = st.selectbox("Format", style_options, index=cur_style_idx)
            with c_spk:
                default_voice = DEFAULT_VOICE_BY_LANG.get(language_code, ALL_VOICE_IDS[0])
                default_idx = ALL_VOICE_IDS.index(default_voice) if default_voice in ALL_VOICE_IDS else 0
                preferred_speaker = st.selectbox("Default Voice", ALL_VOICE_IDS, index=default_idx)

            if st.button("🎬 Direct with Sarvam 105B", type="primary", use_container_width=True):
                with st.spinner("Directing native-script scenes with Sarvam 105B..."):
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
                        "Used deterministic fallback chunker (Sarvam 105B unavailable or invalid JSON)."
                    )
                elif result.get("error"):
                    st.error(result["error"])
                else:
                    st.success(f"Directed {len(result['scenes'])} expressive scene(s).")

    with right:
        with st.container(border=True):
            st.markdown("#### 2 · Mixer & Tag Palette")
            pace = st.slider("Pace", 0.5, 2.0, 1.0, 0.05)
            pitch = st.slider("Pitch", -0.5, 0.5, 0.0, 0.05)
            loudness = st.slider("Loudness", 0.5, 2.0, 1.0, 0.05)
            run_qa = st.toggle("Auto-verify with Saaras STT", value=True)

            emo_html = "".join(
                f'<span class="kd-tag-emo">{html.escape(t)}</span>' for t in ALLOWED_EMOTION_TAGS
            )
            sfx_html = "".join(
                f'<span class="kd-tag-sfx">{html.escape(t)}</span>' for t in ALLOWED_SOUND_TAGS
            )
            st.markdown(
                f"""
                <div style="margin-top:0.4rem;">
                    <div class="kd-diff-label">Emotion Tags (8)</div>
                    <div class="kd-tag-row">{emo_html}</div>
                    <div class="kd-diff-label">Sound Tags (4)</div>
                    <div class="kd-tag-row">{sfx_html}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.caption(f"Target `<= {MAX_LINE_CHARS}` chars/line · hard TTS limit `{MAX_TTS_CHARS}`.")

    scenes: list[dict[str, Any]] = st.session_state.get("studio_scenes", [])
    if not scenes:
        st.markdown(
            """
            <div class="kd-diff-box" style="text-align:center; padding:1.6rem; margin-top:1rem; color:#94A3B8;">
                Pick a starter above or paste a script idea, then click
                <strong style="color:#FCD34D;">Direct with Sarvam 105B</strong>
                to generate editable, tagged scenes.
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    st.markdown("### 3 · Scene Timeline")
    edited_scenes: list[dict[str, Any]] = []
    lang_codes_all = list(LANGUAGE_OPTIONS.values())

    for idx, scene in enumerate(scenes):
        with st.container(border=True):
            h1, h2, h3 = st.columns([1.8, 1.4, 0.9])
            with h1:
                st.markdown(f"**Scene {idx + 1:02d}**")
                if scene.get("direction_note"):
                    st.caption(scene["direction_note"])
            with h2:
                spk = scene.get("speaker", preferred_speaker)
                spk_idx = ALL_VOICE_IDS.index(spk) if spk in ALL_VOICE_IDS else 0
                selected_spk = st.selectbox(
                    "Voice", ALL_VOICE_IDS, index=spk_idx, key=f"scene_spk_{idx}", label_visibility="collapsed"
                )
            with h3:
                lv = scene.get("language_code", language_code)
                li = lang_codes_all.index(lv) if lv in lang_codes_all else 0
                selected_lang = st.selectbox(
                    "Lang", lang_codes_all, index=li, key=f"scene_lang_{idx}", label_visibility="collapsed"
                )

            edited_text = st.text_area(
                "Tagged script",
                value=scene.get("text", ""),
                height=80,
                key=f"scene_text_{idx}",
                label_visibility="collapsed",
            )
            char_len = len(edited_text)
            pct = min(100, int((char_len / MAX_TTS_CHARS) * 100))
            bar_color = "#F43F5E" if char_len > MAX_TTS_CHARS else ("#F59E0B" if char_len > 420 else "#10B981")
            st.markdown(
                f'<div class="kd-charbar"><div class="kd-charbar-fill" style="width:{pct}%;background:{bar_color};"></div></div>'
                f'<div class="kd-card-meta" style="margin-bottom:0;">{char_len} / {MAX_TTS_CHARS} chars</div>',
                unsafe_allow_html=True,
            )

            edited_scenes.append(
                {
                    "scene": idx + 1,
                    "speaker": selected_spk,
                    "language_code": selected_lang,
                    "text": edited_text,
                    "direction_note": scene.get("direction_note", ""),
                }
            )

    if st.button("🔊 Synthesize All Scenes", type="primary", use_container_width=True):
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
            progress.progress((idx + 1) / total_scenes, text=f"Scene {idx + 1}/{total_scenes} done")

        st.session_state["studio_scenes"] = edited_scenes
        st.session_state["studio_clips"] = clips
        st.success("All scenes synthesized.")

    clips = st.session_state.get("studio_clips", {})
    if clips:
        st.markdown("### 4 · Playback & Saaras QA")
        wav_paths: list[str] = []
        for idx in sorted(clips.keys()):
            entry = clips[idx]
            tts = entry["tts"]
            qa = entry["qa"]
            with st.container(border=True):
                st.markdown(
                    f'<div class="kd-card-head">'
                    f'<span class="kd-card-title">Scene {idx + 1:02d} · {html.escape(entry["scene"]["speaker"])}</span>'
                    f'<span class="kd-pill">{tts.get("latency_ms", 0)} ms</span>'
                    f"</div>",
                    unsafe_allow_html=True,
                )
                if tts.get("ok") and Path(tts["out_path"]).exists():
                    wav_paths.append(tts["out_path"])
                    st.audio(tts["out_path"], format="audio/wav")
                else:
                    st.error(tts.get("error") or "Synthesis failed.")

                if tts.get("warnings"):
                    st.warning(f"Warnings: {tts['warnings']}")
                if qa and not qa.get("error"):
                    badge = (
                        f'<span class="kd-pill kd-pill-err">Tag Leak: {", ".join(qa.get("leaked_tags") or [])}</span>'
                        if qa.get("tag_leak_detected")
                        else f'<span class="kd-pill kd-pill-ok">No Leak · {int(qa.get("word_overlap_ratio", 0) * 100)}% overlap</span>'
                    )
                    st.markdown(
                        f'<div class="kd-diff-box">'
                        f'<div class="kd-diff-label">Saaras Transcript</div>'
                        f'{html.escape(qa.get("transcript") or "(empty)")}'
                        f"</div>{badge}",
                        unsafe_allow_html=True,
                    )
                if tts.get("request_id"):
                    st.caption(f"request_id: `{tts['request_id']}`")

        if len(wav_paths) > 1:
            stitched = stitch_clips(wav_paths, str(STUDIO_AUDIO_DIR / "studio_master.wav"))
            if stitched:
                with st.container(border=True):
                    st.markdown("**Master Stitched Track**")
                    st.audio(stitched, format="audio/wav")


def render_gallery_tab(records: list[dict[str, Any]]) -> None:
    if not records:
        st.info(
            "No benchmark results found in `benchmarks/results.json`. "
            "Run `python benchmarks/run_benchmarks.py --limit 3` to generate test clips."
        )
        return

    df = pd.DataFrame(records)
    categories = sorted(df["category"].dropna().unique().tolist()) if "category" in df else []
    languages = sorted(df["language_code"].dropna().unique().tolist()) if "language_code" in df else []

    with st.container(border=True):
        f1, f2, f3 = st.columns([1.4, 1.2, 1.0])
        with f1:
            selected_cats = st.multiselect("Category", categories, default=categories)
        with f2:
            selected_langs = st.multiselect("Language", languages, default=languages)
        with f3:
            status_filter = st.selectbox(
                "Status",
                ["All", "Has warnings", "Tag leak detected", "Failed (TTS error)", "Unrated", "Clean pass"],
            )

    filtered_indexed: list[tuple[int, dict[str, Any]]] = [
        (i, r)
        for i, r in enumerate(records)
        if (not selected_cats or r.get("category") in selected_cats)
        and (not selected_langs or r.get("language_code") in selected_langs)
    ]

    if status_filter == "Tag leak detected":
        filtered_indexed = [(i, r) for i, r in filtered_indexed if r.get("tag_leak_detected")]
    elif status_filter == "Has warnings":
        filtered_indexed = [(i, r) for i, r in filtered_indexed if r.get("warnings")]
    elif status_filter == "Failed (TTS error)":
        filtered_indexed = [(i, r) for i, r in filtered_indexed if not r.get("ok")]
    elif status_filter == "Unrated":
        filtered_indexed = [(i, r) for i, r in filtered_indexed if not r.get("human_rating")]
    elif status_filter == "Clean pass":
        filtered_indexed = [
            (i, r)
            for i, r in filtered_indexed
            if r.get("ok") and not r.get("tag_leak_detected") and not r.get("warnings")
        ]

    filtered = [r for _, r in filtered_indexed]
    total = len(filtered)
    ok_count = sum(1 for r in filtered if r.get("ok"))
    warn_count = sum(1 for r in filtered if r.get("warnings"))
    rated_count = sum(1 for r in filtered if r.get("human_rating"))
    lats = [r.get("latency_ms", 0) for r in filtered if r.get("ok") and r.get("latency_ms", 0) > 0]
    avg_lat = f"{int(sum(lats) / len(lats))} ms" if lats else "N/A"
    min_max = f"{min(lats)}–{max(lats)} ms" if lats else "No latency data"

    render_kpi_strip(
        [
            ("Filtered Takes", str(total), f"{ok_count}/{total} TTS succeeded"),
            ("API Warnings", str(warn_count), "Resolved/conflicting tag alerts"),
            ("Human Rated", f"{rated_count}/{total}", "Saved directly to results.json"),
            ("Avg Latency", avg_lat, min_max),
        ]
    )

    if not filtered_indexed:
        st.warning("No clips match the current filters.")
        return

    rating_options = ["Unrated", "Performed", "Weak", "Skipped"]

    for start in range(0, len(filtered_indexed), 2):
        cols = st.columns(2, gap="medium")
        for col, (orig_idx, r) in zip(cols, filtered_indexed[start : start + 2]):
            with col:
                with st.container(border=True):
                    if r.get("tag_leak_detected"):
                        pill = '<span class="kd-pill kd-pill-err">TAG LEAK</span>'
                    elif r.get("warnings"):
                        pill = '<span class="kd-pill kd-pill-warn">WARNING</span>'
                    elif r.get("ok"):
                        pill = '<span class="kd-pill kd-pill-ok">TTS OK</span>'
                    else:
                        pill = '<span class="kd-pill kd-pill-err">ERROR</span>'

                    st.markdown(
                        f'<div class="kd-card-head">'
                        f'<span class="kd-card-title">{html.escape(str(r.get("id")))} '
                        f'<span style="color:#64748B;font-weight:500;">· take {r.get("take", 1)}</span></span>'
                        f"{pill}</div>"
                        f'<div class="kd-card-meta">'
                        f'{html.escape(str(r.get("category")))} · '
                        f'{html.escape(str(r.get("language_code")))} · '
                        f'{html.escape(str(r.get("speaker")))} · '
                        f'{r.get("latency_ms", 0)} ms'
                        f"</div>",
                        unsafe_allow_html=True,
                    )

                    audio_rel = r.get("audio_path") or r.get("out_path") or ""
                    audio_abs = PROJECT_ROOT / audio_rel if audio_rel else None
                    if audio_abs and audio_abs.exists():
                        st.audio(str(audio_abs), format="audio/wav")
                    else:
                        st.caption("Audio clip not found on disk.")

                    st.markdown(
                        f'<div class="kd-diff-box">'
                        f'<div class="kd-diff-label">Input Prompt</div>'
                        f'{html.escape(str(r.get("text", "")))}'
                        f"</div>"
                        f'<div class="kd-diff-box">'
                        f'<div class="kd-diff-label">Saaras Transcript · {int(float(r.get("word_overlap_ratio", 0.0)) * 100)}% overlap</div>'
                        f'{html.escape(str(r.get("transcript") or "(empty)"))}'
                        f"</div>",
                        unsafe_allow_html=True,
                    )

                    if r.get("warnings"):
                        st.warning("; ".join(str(w) for w in r["warnings"]))
                    if r.get("leaked_tags"):
                        st.error(f"Leaked tags: {', '.join(r['leaked_tags'])}")
                    if r.get("error"):
                        st.error(f"Error: {r['error']}")

                    # Inline Human Rating & Notes
                    rc1, rc2 = st.columns([1.0, 2.0])
                    cur_rating = r.get("human_rating") or "Unrated"
                    r_idx = rating_options.index(cur_rating) if cur_rating in rating_options else 0
                    with rc1:
                        new_rating = st.selectbox(
                            "Ear check",
                            rating_options,
                            index=r_idx,
                            key=f"hr_{orig_idx}",
                            label_visibility="collapsed",
                        )
                    with rc2:
                        new_note = st.text_input(
                            "Notes",
                            value=r.get("notes") or "",
                            placeholder="Add listening notes...",
                            key=f"hn_{orig_idx}",
                            label_visibility="collapsed",
                        )

                    b1, b2 = st.columns([1, 2])
                    with b1:
                        if st.button("Save rating", key=f"save_{orig_idx}", use_container_width=True):
                            records[orig_idx]["human_rating"] = "" if new_rating == "Unrated" else new_rating
                            records[orig_idx]["notes"] = new_note.strip()
                            save_benchmark_results(records)
                            st.toast(f"Saved rating for {r.get('id')} (take {r.get('take', 1)})")
                    with b2:
                        with st.expander("Metadata"):
                            st.caption(f"request_id: `{r.get('request_id') or 'N/A'}`")
                            st.caption(f"Expected: {r.get('expected_behavior') or '-'}")


def render_export_tab(records: list[dict[str, Any]]) -> None:
    if not records:
        st.info(
            "No benchmark results found yet (`benchmarks/results.json`). "
            "Run `python benchmarks/run_benchmarks.py --limit 3` first."
        )
        return

    with st.container(border=True):
        st.markdown("#### Submission Export Hub")
        st.caption(
            "Automatically builds `FEEDBACK_REPORT.md` from `benchmarks/results.json`, "
            "including your saved Human Ratings, listening notes, `request_id`, warnings, and Min/Max latency."
        )
        a1, a2, a3 = st.columns(3)
        with a1:
            if st.button("🔄 Regenerate FEEDBACK_REPORT.md", type="primary", use_container_width=True):
                md_report = generate_feedback_report(RESULTS_JSON_PATH, PROJECT_ROOT / "FEEDBACK_REPORT.md")
                st.session_state["generated_report_md"] = md_report
                st.success("Updated FEEDBACK_REPORT.md on disk.")

        md_report = st.session_state.get("generated_report_md") or generate_feedback_report(
            RESULTS_JSON_PATH, PROJECT_ROOT / "FEEDBACK_REPORT.md"
        )
        csv_data = pd.DataFrame(records).to_csv(index=False)

        with a2:
            st.download_button(
                "⬇️ Download FEEDBACK_REPORT.md",
                data=md_report,
                file_name="FEEDBACK_REPORT.md",
                mime="text/markdown",
                use_container_width=True,
            )
        with a3:
            st.download_button(
                "⬇️ Download results.csv",
                data=csv_data,
                file_name="results.csv",
                mime="text/csv",
                use_container_width=True,
            )

    st.markdown('<div class="kd-report-shell">', unsafe_allow_html=True)
    st.markdown(md_report)
    st.markdown("</div>", unsafe_allow_html=True)


def main() -> None:
    records = load_benchmark_results()
    render_header(records)
    tab_studio, tab_gallery, tab_export = st.tabs(
        ["🎭 Audio Studio", "🧪 Stress-Test Gallery", "📄 Export Report"]
    )
    with tab_studio:
        render_studio_tab()
    with tab_gallery:
        render_gallery_tab(records)
    with tab_export:
        render_export_tab(records)


if __name__ == "__main__":
    main()
