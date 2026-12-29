# KathaDirector

**Expressive AI Audio Studio & Automated TTS QA Lab**  
Built for the **Sarvam Year-End Hackathon** (*Beta Testers Track*).

KathaDirector turns raw story beats, spoken ideas, or uploaded scripts into directed, expressive audio across **10 Indian languages + Indian English** — and pairs the studio with a **312-clip automated QA & forensic lab** (including **20× statistical failure-rate replication**) that catches silent tag leaks, acoustic whisper fade, reasoning-token blowups, number drops, and text-normalization defects on **Sarvam's latest TTS model**.

> **Full Beta-Tester Report:** See [`FEEDBACK_REPORT.md`](FEEDBACK_REPORT.md) for every reproducible `request_id`, WAV clip reference, acoustic metric, and API recommendation.

---

## Why KathaDirector?

Expressive TTS fails in subtle ways that HTTP `200 OK` and empty `warnings: []` never catch:
- Unsupported or closing tags (`[YAWN]`, `[/LAUGH]`) silently read aloud as real words.
- Long `<whisper>` passages drift `+3 dB` louder mid-clip back to full voice.
- Malformed or homoglyph tags read `<` and `>` aloud as *"less than … greater than"*.
- `sarvam-105b` can burn `95–99%` of its completion budget in reasoning tokens on simple structured JSON prompts.

KathaDirector closes the loop in one app: **Direct → Sanitize (`shield.py`) → Translate → Synthesize → Verify (Saaras STT + DSP + ML QA) → Export Evidence**.

---

## 9 Sarvam AI Products — Genuinely Wired End to End

| Sarvam Product | Module | What It Powers |
| --- | --- | --- |
| **Sarvam 105B** | `director.py` | Default script director turning raw ideas into `<= 450`-char native-script scenes with strict emotion/sound tags |
| **Token Factory** | `director.py` | Fast open-weight director option (`gemma4`, `glm5.3-flash` via `completions_v2`) — bypasses `sarvam-105b`'s reasoning-token overhead for rapid JSON scene generation |
| **Sarvam Prism** | `prism_judge.py` | System-1 decision model (`sarvam-prism`, `output_tokens=0`) powering **Prism Auto-Tag** (8-emotion classifier + 0–3 intensity) and automated QA verdict classification (`PASS`/`NORMALIZED`/`TAG_LEAK`/`CONTENT_ERROR`) |
| **Sarvam's Latest TTS Model** | `tts_client.py` | Expressive synthesis (`<= 500` chars, `timeout=90`), 18 voices across 4 categories, `request_id` & `warnings` capture |
| **Saaras Speech-to-Text** | `qa_checker.py` | Automated back-transcription for tag-leakage detection, `WER`/`CER`, and S/D/I word-alignment scoring |
| **Mayura Translate** | `translator.py` | Native-script translation (`mode="formal"`, `output_script="fully-native"`) with automatic voice sync & re-synthesis |
| **Sarvam Dictate** | `doc_voice.py` | 1-click browser `MediaRecorder` mic dictation straight into the script box |
| **Document AI** | `doc_voice.py` | Parses uploaded script documents directly into synthesizable scenes |
| **Voice Agents (Samvaad)** | `voice_agent.py` | Headless `sarvam-conv-ai-sdk` integration connecting to the **KathaDirector Pitch Assistant** agent (`POST /api/voice-agent/pitch`, no PyAudio required) |

---

## Zero-Credit QA & Safety Engine

- **`shield.py` (Sub-Millisecond Preflight Sanitizer):** Strips unknown/closing tags (`[YAWN]`, `[/LAUGH]`, HTML/SSML/Markdown), repairs unclosed emotion tags, deduplicates conflicting emotion tags (preventing silent `last-tag-wins` flips), and splits `>500`-char passages at sentence boundaries while carrying the active emotion tag across chunks.
- **`audio_metrics.py` (DSP Acoustic Truth Engine):** Pure-`numpy` WAV analysis measuring duration, RMS energy (dBFS), high-frequency breathiness, and start-to-end dB drift (`whisper_fade` detection).
- **`ml_qa.py` (Statistical Anomaly & QA Scorer):** Pure-`numpy` median/MAD anomaly scoring and `0–100` composite QA score per clip.
- **`qa_checker.py` (Standard Speech Metrics):** `RTF` (real-time factor), `WER`, `CER`, and S/D/I insertion/deletion/substitution alignment.

---

## Supported Languages (10 Indian Languages + `en-IN`)

`hi-IN` (Hindi) · `en-IN` (Indian English) · `ta-IN` (Tamil) · `te-IN` (Telugu) · `kn-IN` (Kannada) · `mr-IN` (Marathi) · `pa-IN` (Punjabi) · `bn-IN` (Bengali) · `gu-IN` (Gujarati) · `ml-IN` (Malayalam) · `od-IN` (Odia)

---

## Key Verified Findings (`312` Live Clips Across `9` Suites)

| Suite | Clips | Headline Finding |
| --- | --- | --- |
| **Core Adversarial Suite** (`benchmarks/run_benchmarks.py`) | 32 | `32/32` OK, `p50=1651 ms`, `p95=3577 ms`, `avg_rtf=0.212×`, `avg_wer=5.8%`, `avg_qa_score=97/100`. Silent leaks (`warnings: []`): `[YAWN]` → *"You're on."*, `[/LAUGH]` → *"बाय।"*. DSP caught **`+3.17 dB`** EN & **`+2.99 dB`** HI whisper fade. |
| **Director Model Findings** (`director.py`) | — | `sarvam-105b` spent `3,999/4,000` tokens in `reasoning_tokens` at `reasoning_effort="low"` (`content=None`); rejected `reasoning_effort="none"` with HTTP `400`. |
| **Deep Probe Suite** (`benchmarks/deep_probe.py`) | 13 | Hidden semantic aliases (`<excited>→<happy>`, `[GIGGLE]→[LAUGH]`), symmetric `last-tag-wins`, `3.995×` linear `pace` scaling, and `48.74s` Devanagari clip hitting sync Saaras STT's `30s` limit. |
| **Wild Adversarial Harnesses** (`benchmarks/wild_harnesses.py`) | 22 | Telephone Game (`TTS→STT×4`): EN `WER=0.000` all 4 gens. 8-Emotion Matrix: `<shout>` loudest (`-14.18 dBFS`). Tag-Smuggling Fuzzing: `6/6` malformed tags read `<` and `>` aloud (`5/6` with `warnings: []`). |
| **Round 2 Extreme Probes** (`benchmarks/extreme_probes.py`) | 10 | `gemma4` **`12.6×` faster** than `sarvam-105b` on HI JSON (`1.6s` vs `20.6s`); **`sarvam-105b` won TA `3×`**. **Sarvam Prism `8/8 (100%)`** emotion accuracy (`output_tokens=0`). Voice Agent forensic: `-45.27 dBFS` floor, `32.28 dB` SNR. |
| **Round 3–5 Forensics & Controlled** (`master_checklist_probes.py`, `round4_forensics.py`, `round5_controlled.py`) | 121 | **`0/86` true clipping runs** (`>= 3` samples); minor inter-sample peaks up to `+0.33 dBTP`. `<angry>` stretched **`+35%` slower** than `<calm>` at `pace=0.7`. Binary `10110101` grouped as `"101, 101, 01"`. Telugu 3-script produced exact `1.68s` parity. |
| **Round 6 & 20× Failure-Rate Replication** (`round6_gold.py`, `failure_rates_20x.py`) | 114 | **`mg/kg` → `"by"` (`20/20`, 100%)**, **HTML/underscore read aloud (`20/20`, 100%)**, **second `1998` dropped (`19/20`, 95%)**, **`Dr.` → `"Doctor"` (`15/20`, 75%)** — all with `0/20` API warnings. `G08` emojis stripped cleanly; `G11` prompt-injection safe. |

See [`FEEDBACK_REPORT.md`](FEEDBACK_REPORT.md) for every `request_id`, transcript, and WAV path.

---

## Project Structure

```text
kathadirector/
├── server.py                # Fast Starlette + Uvicorn web server & JSON API (Render entrypoint)
├── static/index.html        # Zero-build 3-tab HTML/JS/Chart.js Studio & QA Lab UI
├── app.py                   # Alternate Streamlit UI
├── director.py              # Sarvam 105B + Token Factory (gemma4/glm5.3-flash) script director
├── prism_judge.py           # Sarvam Prism (System-1) emotion auto-tagger & QA verdict judge
├── voice_agent.py           # Sarvam Voice Agents (Samvaad) headless pitch assistant client
├── tts_client.py            # Wrapper for Sarvam's latest TTS model (18 voices, 11 langs)
├── qa_checker.py            # Saaras STT back-transcription, WER/CER & S/D/I alignment
├── translator.py            # Mayura native-script translation
├── doc_voice.py             # Sarvam Dictate (mic) & Document AI parser
├── shield.py                # Sub-millisecond deterministic preflight tag sanitizer
├── audio_metrics.py         # Pure-numpy DSP acoustic analyzer (RMS, HF ratio, dB drift)
├── ml_qa.py                 # Pure-numpy median/MAD anomaly & 0–100 QA scorer
├── render.yaml              # Render cloud deployment config
├── requirements.txt
├── .env.example
├── FEEDBACK_REPORT.md       # Full reproducible beta-tester report (Sections 1–8)
└── benchmarks/
    ├── prompts.json         # 20 targeted adversarial stress-test prompts
    ├── run_benchmarks.py    # Core 32-take batch runner
    ├── deep_probe.py        # 13-probe surgical discovery suite
    ├── wild_harnesses.py    # 22-probe Telephone Game, Emotion Matrix & Security Fuzzer
    ├── export_report.py     # Auto-generates FEEDBACK_REPORT.md from benchmark outputs
    ├── WILD_HARNESS_REPORT.md
    ├── results.json / results.csv
    ├── deep_probe_results.json
    ├── wild_results.json
    └── audio_samples/       # 67 generated WAV clips
```

---

## Quick Start

### 1. Prerequisites
- Python 3.10+ (Render uses `3.11.9`)
- A Sarvam AI API subscription key
- *(Optional)* `ffmpeg` on `PATH` for multi-scene WAV stitching via `pydub`

### 2. Install & Configure

```bash
git clone https://github.com/Dhinakarg/KathaDirector.git
cd KathaDirector
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Set your key in `.env`:

```env
SARVAM_API_KEY=your_sarvam_api_subscription_key_here
```

### 3. Run the Web App (Recommended)

```bash
python server.py
```

Open `http://localhost:8000` (or deploy straight to Render using `render.yaml`).

*(Optional legacy Streamlit UI: `streamlit run app.py`)*

### 4. Re-Run the Automated QA Suites

```bash
# Quick smoke test (3 prompts)
python benchmarks/run_benchmarks.py --limit 3

# Targeted categories
python benchmarks/run_benchmarks.py --category flaky_tags
python benchmarks/run_benchmarks.py --category regional_fallback

# Surgical deep probes (13 clips)
python benchmarks/deep_probe.py

# Wild adversarial harnesses (22 clips)
python benchmarks/wild_harnesses.py

# Regenerate FEEDBACK_REPORT.md
python benchmarks/export_report.py
```

---

## References

- [Sarvam AI Documentation](https://docs.sarvam.ai/)
- [Sarvam AI Python SDK (`sarvamai`)](https://pypi.org/project/sarvamai/)
