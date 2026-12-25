# KathaDirector

**Expressive AI Audio Drama & Ad Studio + Automated TTS Stress-Testing Harness**  
Built for the Sarvam Year-End Hackathon (Beta Testers track).

KathaDirector turns raw story beats or ad briefs into directed, native-script audio scenes and runs automated adversarial benchmarks against **Sarvam's latest TTS model** to surface latency, API warnings, tag leakage, and regional fallback behavior.

## Architecture

KathaDirector orchestrates three Sarvam AI capabilities end to end:

1. **Sarvam 105B (`director.py`)** — Converts a raw idea into a JSON list of short (`<= 450` char), native-script scenes directed strictly with the 12 supported emotion/sound tags, with a deterministic fallback chunker if the LLM call fails or returns invalid JSON.
2. **Sarvam's latest TTS model (`tts_client.py`)** — Synthesizes each scene with `timeout=90`, enforces the `<= 500` character limit, records wall-clock latency, captures `request_id` and `warnings`, decodes base64 WAV output, and optionally stitches clips via `pydub` (falling back gracefully to individual clips when `ffmpeg` is unavailable).
3. **Saaras Speech-to-Text (`qa_checker.py`)** — Transcribes generated WAV clips back to text to detect literal tag leakage and calculate a word-overlap score against the cleaned script.

## Folder Structure

```text
kathadirector/
├── app.py                   # 3-tab Streamlit web app (Studio, Gallery, Export)
├── director.py              # Sarvam 105B script chunker & tag injector
├── tts_client.py            # Wrapper for Sarvam's latest TTS model
├── qa_checker.py            # Saaras STT tag-leakage & drop detector
├── requirements.txt
├── .env.example
├── .gitignore
├── benchmarks/
│   ├── prompts.json         # 20 targeted adversarial stress-test prompts
│   ├── run_benchmarks.py    # Batch CLI runner (saves results.json, results.csv & WAVs)
│   └── audio_samples/       # Generated WAV clips (.gitkeep tracked)
├── FEEDBACK_REPORT.md       # Structured beta tester bug report template
└── README.md
```

## Setup

### 1. Prerequisites
- Python 3.10+
- A Sarvam AI API subscription key
- *(Optional)* `ffmpeg` on `PATH` if you want `pydub` to stitch multiple scene clips into a single master WAV in the Audio Studio tab.

### 2. Install Dependencies

```bash
cd kathadirector
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Configure Environment Variables

Copy `.env.example` to `.env` and add your API key:

```bash
cp .env.example .env
```

```env
SARVAM_API_KEY=your_sarvam_api_subscription_key_here
```

## Usage

### Run the Streamlit Web App

```bash
streamlit run app.py
```

The app opens with three tabs:
- **Audio Studio:** Enter a story or ad idea, direct it with Sarvam 105B, edit tags/speakers/prosody, synthesize audio with Sarvam's latest TTS model, and review latency, `request_id`, warnings, and Saaras QA results inline.
- **Stress-Test Gallery:** Load `benchmarks/results.json`, filter by category, language, or status (tag leaks / warnings / errors), and play saved WAV clips side-by-side alongside their prompts and transcripts.
- **Export Report:** Download a Markdown bug report (`FEEDBACK_REPORT.md`) and `results.csv` generated directly from `benchmarks/results.json`.

### Run the Automated Stress-Test Harness

Run a small slice first to verify credentials without burning credits:

```bash
python benchmarks/run_benchmarks.py --limit 3
```

Filter by category:

```bash
python benchmarks/run_benchmarks.py --category flaky_tags
python benchmarks/run_benchmarks.py --category regional_fallback
```

Run the full 20-prompt benchmark suite (3 takes each for flaky tags):

```bash
python benchmarks/run_benchmarks.py --overwrite
```

Generated artifacts:
- `benchmarks/audio_samples/<id>_take<k>.wav`
- `benchmarks/results.json`
- `benchmarks/results.csv`

## References

- [Sarvam AI Documentation](https://docs.sarvam.ai/)
- [Sarvam AI Python SDK (`sarvamai`)](https://pypi.org/project/sarvamai/)

