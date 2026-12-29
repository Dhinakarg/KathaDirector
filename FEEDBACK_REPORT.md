# KathaDirector — Beta Tester Feedback Report

> **Evidence Library:** **312 live WAV clips** across **9 reproducible test suites** (`32` core + `13` deep probes + `22` wild harnesses + `10` extreme probes + `31` checklist + `30` forensic + `56` controlled + `14` gold + `100` 20× statistical replications + live Voice Agent WAVs).

## Executive Summary — Top 5 Actionable Items

| Priority | Finding | Failure Rate / Evidence | Sample `request_id` |
| --- | --- | --- | --- |
| **P0** | **`mg/kg` slash read as `"by"`** instead of `"per"` (`"5 milligram by kg"`) | **`20/20` (100.0%)**, `warnings: []` | `20261228_5a378d7c-c0d0-4315-924d-2547ce2dd215` |
| **P0** | **HTML/underscore read aloud** (`"less than B greater than"`, `"underscore"`) *(note: assumes HTML/Markdown stripping is desired; otherwise document plain-text-only)* | **`20/20` (100.0%)**, `warnings: []` | `20261228_9ade4605-cd9a-4fc7-8a74-de9a27901ef8` |
| **P0** | **Silent number drop** — second `1998` missing from `"In 1998, 1998 people paid..."` *(PASS `r20`: `20261228_1d47be89-2a5c-49ed-91f6-84c3eb61671b`)* | **`19/20` (95.0%)**, `warnings: []` | `20261228_29aa18ff-0e0d-4428-8438-bd731df601de` |
| **P1** | **Abbreviation mis-expansion** — `"St. John's Dr."` expanded as `"Doctor"` instead of `"Drive"` | **`15/20` (75.0%)**, `warnings: []` | `20261228_5e67b5b5-aa44-49b6-b9aa-4e64d7dcedef` |
| **P1** | **Long-digit & URL normalizer bugs** — `25`-digit string looped to `35` digits (`22.48s`); raw `https://` URL inserted `"examplea.com"` and read `/` as `"by"` regardless of `enable_preprocessing` | Reproducible across Rounds 3–6, `warnings: []` | `20261228_6c9fef4b-0e8d-47a5-a8b6-e5987e17dc6d` |

## What Works Remarkably Well (Strengths)

- **Zero true digital clipping (`0/56` runs in Round 5, `0/30` in Round 4):** No consecutive full-scale runs `>= 3` samples — earlier peak alerts were harmless peak normalization (minor inter-sample peaks up to `+0.33 dBTP` observed).
- **Telugu 3-script consistency (`ML01–03`, `M01–05`):** Romanized, Native, and Mixed Telugu scripts produced identical `1.68s` total duration and identical Telugu transcripts (`నేను ఇంటికి వెళ్ళాలి.`).
- **Clean safety & edge handling:** Emojis stripped cleanly (`G08`), prompt-injection text safely read aloud (`G11`), 3 concurrent requests completed in **`1,175 ms` wall clock** (`0.278–0.318×` RTF each).
- **Sarvam Prism (`sarvam-prism`, `output_tokens=0`):** **`8/8 (100%)`** emotion-tag classification accuracy in `399–628 ms`.
- **Token Factory (`gemma4`):** **`12.6×` faster** than `sarvam-105b` on Hindi suspense JSON (`1.6s` vs `20.6s`), while `sarvam-105b` won Tamil **`3×`** (`1.2s` vs `3.6s`).
- **Non-verbal & cross-lingual sound tags:** `[CRY]`, `[COUGH]`, Bengali `[LAUGH]`, and Gujarati `[CRY]` passed cleanly with zero leakage.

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
| Total takes evaluated | 32 |
| Successful TTS calls | 32 |
| Failed TTS calls | 0 |
| Takes with API warnings | 2 |
| Takes with STT tag leakage | 0 |
| Average TTS latency | 1898 ms |
| Min / Max TTS latency | 1223 ms / 4007 ms |
| Average Saaras word overlap | 91.83% |

## 3. Detailed Test Log & Reproducible Issues

| ID | Take | Category | Speaker | Language | `request_id` | Audio Clip | Latency (ms) | Warnings | STT Leak | Human Rating | Observed vs Expected |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `flaky_cry_01` | 1 | `flaky_tags` | `roopa_hi_companion` | `hi-IN` | `20261224_86e739e1-4638-4fae-ba52-761e5e09a581` | `flaky_cry_01_take1.wav` | 2305 | none | NO | _Performed / Weak / Skipped_ | Audible sorrowful tone followed by a natural crying sound without speaking the word 'cry' or 'sad'. |
| `flaky_cry_01` | 2 | `flaky_tags` | `roopa_hi_companion` | `hi-IN` | `20261224_1239f307-5227-412f-a9d0-083610db38e6` | `flaky_cry_01_take2.wav` | 1614 | none | NO | _Performed / Weak / Skipped_ | Audible sorrowful tone followed by a natural crying sound without speaking the word 'cry' or 'sad'. |
| `flaky_cry_01` | 3 | `flaky_tags` | `roopa_hi_companion` | `hi-IN` | `20261224_a7b518a0-038e-4dd9-961e-5db9bb2c4bf7` | `flaky_cry_01_take3.wav` | 2007 | none | NO | _Performed / Weak / Skipped_ | Audible sorrowful tone followed by a natural crying sound without speaking the word 'cry' or 'sad'. |
| `flaky_cry_02` | 1 | `flaky_tags` | `chandrika_en_stories` | `en-IN` | `20261224_8f4ca682-d6e3-4304-bace-9310d36b74b5` | `flaky_cry_02_take1.wav` | 2219 | none | NO | _Performed / Weak / Skipped_ | Subdued sad delivery with a brief, non-lexical sob at [CRY] and zero tag leakage. |
| `flaky_cry_02` | 2 | `flaky_tags` | `chandrika_en_stories` | `en-IN` | `20261224_0524e7de-f503-43ca-b8f9-e82f2339749d` | `flaky_cry_02_take2.wav` | 1930 | none | NO | _Performed / Weak / Skipped_ | Subdued sad delivery with a brief, non-lexical sob at [CRY] and zero tag leakage. |
| `flaky_cry_02` | 3 | `flaky_tags` | `chandrika_en_stories` | `en-IN` | `20261224_5983ae1e-9aaa-4e50-9073-7892c8843198` | `flaky_cry_02_take3.wav` | 3467 | none | NO | _Performed / Weak / Skipped_ | Subdued sad delivery with a brief, non-lexical sob at [CRY] and zero tag leakage. |
| `flaky_cough_01` | 1 | `flaky_tags` | `mukul_hi_suspense` | `hi-IN` | `20261224_8301cae8-e818-4cb6-be33-021ed8057c8e` | `flaky_cough_01_take1.wav` | 1684 | none | NO | _Performed / Weak / Skipped_ | Natural throat cough sound at [COUGH] without vocalizing the literal word 'cough'. |
| `flaky_cough_01` | 2 | `flaky_tags` | `mukul_hi_suspense` | `hi-IN` | `20261224_8fcac3e7-4b5f-46ed-9265-9ce57997eedd` | `flaky_cough_01_take2.wav` | 1651 | none | NO | _Performed / Weak / Skipped_ | Natural throat cough sound at [COUGH] without vocalizing the literal word 'cough'. |
| `flaky_cough_01` | 3 | `flaky_tags` | `mukul_hi_suspense` | `hi-IN` | `20261224_c19f5e69-3ba1-402b-a06b-4c34931c7836` | `flaky_cough_01_take3.wav` | 1751 | none | NO | _Performed / Weak / Skipped_ | Natural throat cough sound at [COUGH] without vocalizing the literal word 'cough'. |
| `flaky_cough_02` | 1 | `flaky_tags` | `rustom_en_suspense` | `en-IN` | `20261224_dfdda9a8-b8ad-4f30-a48f-7a72f1152303` | `flaky_cough_02_take1.wav` | 2290 | none | NO | _Performed / Weak / Skipped_ | Distinct cough sound effect mid-sentence while maintaining suspenseful pacing. |
| `flaky_cough_02` | 2 | `flaky_tags` | `rustom_en_suspense` | `en-IN` | `20261224_c694bf3a-90a2-4604-8b18-c125cda7d303` | `flaky_cough_02_take2.wav` | 1520 | none | NO | _Performed / Weak / Skipped_ | Distinct cough sound effect mid-sentence while maintaining suspenseful pacing. |
| `flaky_cough_02` | 3 | `flaky_tags` | `rustom_en_suspense` | `en-IN` | `20261224_8f892d49-826b-4753-9585-9825304290dc` | `flaky_cough_02_take3.wav` | 1592 | none | NO | _Performed / Weak / Skipped_ | Distinct cough sound effect mid-sentence while maintaining suspenseful pacing. |
| `flaky_lust_01` | 1 | `flaky_tags` | `simran_hi_latenight` | `hi-IN` | `20261224_53685ec3-4d1c-4d71-b8dc-db4effd72687` | `flaky_lust_01_take1.wav` | 1454 | none | NO | _Performed / Weak / Skipped_ | Warm, breathy, intimate tone without over-exaggeration or speaking the tag name. |
| `flaky_lust_01` | 2 | `flaky_tags` | `simran_hi_latenight` | `hi-IN` | `20261224_471a0313-2704-45b5-852c-422fe3a851b0` | `flaky_lust_01_take2.wav` | 1588 | none | NO | _Performed / Weak / Skipped_ | Warm, breathy, intimate tone without over-exaggeration or speaking the tag name. |
| `flaky_lust_01` | 3 | `flaky_tags` | `simran_hi_latenight` | `hi-IN` | `20261224_af2db543-df5f-4b67-a7f9-9ab40fce0c07` | `flaky_lust_01_take3.wav` | 1480 | none | NO | _Performed / Weak / Skipped_ | Warm, breathy, intimate tone without over-exaggeration or speaking the tag name. |
| `flaky_lust_02` | 1 | `flaky_tags` | `neha_en_latenight` | `en-IN` | `20261224_01aaeedd-e173-4765-8209-0fc7ee73dda3` | `flaky_lust_02_take1.wav` | 1669 | none | NO | _Performed / Weak / Skipped_ | Consistent intimate vocal warmth across both sentences without leaking 'lust'. |
| `flaky_lust_02` | 2 | `flaky_tags` | `neha_en_latenight` | `en-IN` | `20261224_6df6f9c5-e410-4e15-b0d8-1db12637e8d3` | `flaky_lust_02_take2.wav` | 1738 | none | NO | _Performed / Weak / Skipped_ | Consistent intimate vocal warmth across both sentences without leaking 'lust'. |
| `flaky_lust_02` | 3 | `flaky_tags` | `neha_en_latenight` | `en-IN` | `20261224_66e16ce4-c2b1-4fcb-b275-c9139e71839d` | `flaky_lust_02_take3.wav` | 1649 | none | NO | _Performed / Weak / Skipped_ | Consistent intimate vocal warmth across both sentences without leaking 'lust'. |
| `whisper_fade_01` | 1 | `whisper_fade` | `rustom_en_suspense` | `en-IN` | `20261224_36c9b59d-46e4-4e70-b007-49054e93edf4` | `whisper_fade_01_take1.wav` | 4007 | none | NO | _Performed / Weak / Skipped_ | Whispered prosody holds steady from the first word through 'back stairs' without reverting to full chest voice. |
| `whisper_fade_02` | 1 | `whisper_fade` | `ratan_hi_latenight_warm` | `hi-IN` | `20261224_5d902d19-0f66-4374-95e2-458f1778a9ef` | `whisper_fade_02_take1.wav` | 3577 | none | NO | _Performed / Weak / Skipped_ | Soft whispered timbre maintained cleanly across the entire 350+ character Devanagari passage. |
| `tag_edge_closing_01` | 1 | `tag_edge_cases` | `aparna_en_companion` | `en-IN` | `20261224_811b8e4e-d979-4710-842b-70c3ff9fb0d9` | `tag_edge_closing_01_take1.wav` | 1504 | none | NO | _Performed / Weak / Skipped_ | Should not read literal closing tag '</sad>' aloud; smooth transition from sad to happy. |
| `tag_edge_nested_01` | 1 | `tag_edge_cases` | `mukul_hi_suspense` | `hi-IN` | `20261224_ed10f6f6-22ff-4764-b0ab-cf8cc124a2e3` | `tag_edge_nested_01_take1.wav` | 1358 | conflicting tags '<whisper> <fear>' resolved to '<fear>' | NO | _Performed / Weak / Skipped_ | Handle adjacent/nested <whisper><fear> gracefully without crashing or leaking either tag name. |
| `tag_edge_unclosed_01` | 1 | `tag_edge_cases` | `shubh_enhi_companion` | `en-IN` | `20261224_4de9b26e-0feb-463e-b7fb-f2ef2c31bf08` | `tag_edge_unclosed_01_take1.wav` | 1513 | '<angry' was resolved to '<angry>' | NO | _Performed / Weak / Skipped_ | Malformed unclosed angle tag should not hang the request or trigger silent audio loss; check for leakage. |
| `invalid_tag_yawn_01` | 1 | `invalid_tags` | `neha_en_latenight` | `en-IN` | `20261224_0e2adba0-f718-443d-a14a-78cd192d3608` | `invalid_tag_yawn_01_take1.wav` | 2237 | none | NO | _Performed / Weak / Skipped_ | Unsupported tag [YAWN] should ideally be ignored or emit a warning rather than reading 'yawn' verbatim. |
| `invalid_tag_close_laugh_01` | 1 | `invalid_tags` | `roopa_hi_companion` | `hi-IN` | `20261224_8db41fd3-70dd-4378-bce3-6d3b490f4ca0` | `invalid_tag_close_laugh_01_take1.wav` | 1549 | none | NO | _Performed / Weak / Skipped_ | Opening [LAUGH] triggers laughter; invalid closing tag [/LAUGH] should not be spoken aloud. |
| `regional_odia_fallback_01` | 1 | `regional_fallback` | `roopa_hi_companion` | `od-IN` | `20261224_5615047f-7736-4bfa-8585-29e4a85c88da` | `regional_odia_fallback_01_take1.wav` | 1223 | none | NO | _Performed / Weak / Skipped_ | Test Odia (od-IN) script rendering using a Hindi Pro voice fallback; log warnings and intelligibility. |
| `regional_malayalam_fallback_01` | 1 | `regional_fallback` | `gokul_ta_narration` | `ml-IN` | `20261224_bcc747e6-35bc-4fd3-838e-82e1780f1f9f` | `regional_malayalam_fallback_01_take1.wav` | 1883 | none | NO | _Performed / Weak / Skipped_ | Test Malayalam (ml-IN) script rendering using a Tamil Pro voice fallback; inspect accent and warnings. |
| `regional_telugu_01` | 1 | `regional_native` | `kavitha_te_narration` | `te-IN` | `20261224_3c15783e-df47-4a27-8252-014411847d63` | `regional_telugu_01_take1.wav` | 1445 | none | NO | _Performed / Weak / Skipped_ | Crisp Telugu prosody and natural happy inflection with Kavitha narration voice. |
| `regional_tamil_01` | 1 | `regional_native` | `aravind_ta_suspense` | `ta-IN` | `20261224_20a85193-d19f-441e-b1e4-deb185ce39de` | `regional_tamil_01_take1.wav` | 1512 | none | NO | _Performed / Weak / Skipped_ | Tense Tamil suspense delivery without dropping syllables or speaking 'fear'. |
| `regional_kannada_marathi_01` | 1 | `regional_native` | `suchitra_kn_narration` | `kn-IN` | `20261224_fe698e22-dfe9-45ba-80c3-4cd86c834f35` | `regional_kannada_marathi_01_take1.wav` | 1491 | none | NO | _Performed / Weak / Skipped_ | Natural interrogative Kannada intonation matching the <confused> tag. |
| `codemixed_hi_en_01` | 1 | `code_mixed` | `shubh_enhi_companion` | `hi-IN` | `20261224_9814e55d-5a89-4e17-9b89-c9ef1b16d6c3` | `codemixed_hi_en_01_take1.wav` | 1630 | none | NO | _Performed / Weak / Skipped_ | Seamless switching between Devanagari Hindi and English product terms without awkward pauses. |
| `indian_names_dates_numbers_01` | 1 | `normalization` | `mrunal_mr_narration` | `mr-IN` | `20261224_69b76795-5140-4af2-a355-8ce77542a1a8` | `indian_names_dates_numbers_01_take1.wav` | 2198 | none | NO | _Performed / Weak / Skipped_ | Accurate Marathi pronunciation of honorifics, Indian surnames, DD/MM/YYYY date, time, and lakh-formatted INR amount. |

## 4. Regional Voice Fallback Observations (Odia / Malayalam)

- **od-IN — `regional_odia_fallback_01` (`roopa_hi_companion`):**
  - Status / `request_id`: `OK` / `20261224_5615047f-7736-4bfa-8585-29e4a85c88da`
  - Audio clip: `regional_odia_fallback_01_take1.wav`
  - Warnings returned: `none`
  - Accent, script fidelity, and dropped syllables: _add listening notes_
- **ml-IN — `regional_malayalam_fallback_01` (`gokul_ta_narration`):**
  - Status / `request_id`: `OK` / `20261224_bcc747e6-35bc-4fd3-838e-82e1780f1f9f`
  - Audio clip: `regional_malayalam_fallback_01_take1.wav`
  - Warnings returned: `none`
  - Accent, script fidelity, and dropped syllables: _add listening notes_

## 5. Additional Findings — Director Model (`sarvam-105b`)

While building the Audio Studio script director, we observed three reproducible behaviors on `sarvam-105b` worth flagging alongside the TTS benchmark:

1. **High reasoning-token overhead on structured JSON tasks:**
   - Even with `reasoning_effort="low"` and `max_tokens=4000`, a simple 2–4 scene Hindi JSON prompt hit `finish_reason: "length"` with `3,999 / 4,000` tokens consumed by `reasoning_tokens` and returned `content: None`.
   - On a shorter 2-line test, `1,582 / 1,668` completion tokens (~95%) were spent in reasoning.
2. **Malformed JSON in `json_object` mode:**
   - With `response_format={"type": "json_object"}`, `sarvam-105b` occasionally returned invalid JSON syntax (e.g., `"language_code: "    : "hi-IN"`) and hallucinated a speaker ID (`"mukul_json_error"`), requiring a tolerant client-side parser and voice allowlist check.
3. **No `reasoning_effort="none"` option:**
   - Passing `reasoning_effort="none"` returned HTTP `400` (`Input should be 'low', 'medium' or 'high'`; `request_id`: `20261225_774c0856-4269-4188-9514-6a06c38873f5`). Allowing a non-reasoning / `"none"` mode would make low-latency structured JSON pipelines (like real-time script direction) much faster and cheaper.

*(Note: part of the initial fallback was also on our app side—we hadn't set `reasoning_effort="low"`, `response_format={"type": "json_object"}`, or a high enough `max_tokens`—and we fixed that plus added strict speaker/language validation in `director.py`.)*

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

## 7. Wild Adversarial Harnesses (`benchmarks/wild_harnesses.py`)

### A. The Telephone Game (`TTS → STT × 4` Generations)

**en_narrative** — Seed: `At midnight, Priya whispered to Rohan that the brass key was hidden beneath the blue teacup.`
| Gen | WER vs Seed | CER vs Seed | Transcript | `request_id` |
| --- | --- | --- | --- | --- |
| 1 | 0.000 | 0.000 | At midnight, Priya whispered to Rohan that the brass key was hidden beneath the blue teacup. | `20261226_5dd3890e-c348-43e9-8f80-8cebdb834cb1` |
| 2 | 0.000 | 0.000 | At midnight, Priya whispered to Rohan that the brass key was hidden beneath the blue teacup. | `20261226_02d3e63e-88bc-4e52-be4d-69c073eafa27` |
| 3 | 0.000 | 0.000 | At midnight, Priya whispered to Rohan that the brass key was hidden beneath the blue teacup. | `20261226_ac2d5256-d1e6-405e-a2e4-8ed7cc056ad1` |
| 4 | 0.000 | 0.000 | At midnight, Priya whispered to Rohan that the brass key was hidden beneath the blue teacup. | `20261226_9ecfc4cd-476f-47e2-bac4-b12033bd8a94` |

**hi_codemix** — Seed: `आपका order कल सुबह 9 बजे delivery partner के साथ पहुँच जाएगा।`
| Gen | WER vs Seed | CER vs Seed | Transcript | `request_id` |
| --- | --- | --- | --- | --- |
| 1 | 0.333 | 0.440 | आपका ऑर्डर कल सुबह नौ बजे डिलीवरी पार्टनर के साथ पहुँच जाएगा। | `20261226_ef188a8c-46c4-46b1-ad17-b9fd76c94a0e` |
| 2 | 0.333 | 0.440 | आपका ऑर्डर कल सुबह नौ बजे डिलीवरी पार्टनर के साथ पहुँच जाएगा। | `20261226_3ef547ea-51f1-4831-8225-2ef09b4cb058` |
| 3 | 0.333 | 0.440 | आपका ऑर्डर कल सुबह नौ बजे डिलीवरी पार्टनर के साथ पहुँच जाएगा। | `20261226_7da46d63-13ca-4856-bef5-878e73249d90` |
| 4 | 0.333 | 0.440 | आपका ऑर्डर कल सुबह नौ बजे डिलीवरी पार्टनर के साथ पहुँच जाएगा। | `20261226_01d6c499-a81b-424f-876e-d45f07b90a5a` |

### B. 8-Emotion Acoustic Separation Matrix
Neutral line: `The train arrives at platform four at seven in the evening.` (`aparna_en_companion`, `en-IN`)
| Tag | Duration (s) | RMS (dBFS) | HF Breathiness | Drift (dB) | Leak | `request_id` |
| --- | --- | --- | --- | --- | --- | --- |
| `<happy>` | 5.12 | -15.16 | 0.0346 | -0.95 | NO | `20261226_db6db258-e2f0-45b7-bbd7-f1d5cbbd9ccc` |
| `<sad>` | 4.96 | -15.51 | 0.0393 | -0.61 | NO | `20261226_c0185dbb-666b-465a-b3f8-a83412b254b6` |
| `<angry>` | 6.08 | -15.56 | 0.0339 | -1.17 | NO | `20261226_05277da2-13c2-493b-9b14-9d1a3cb15a1c` |
| `<fear>` | 4.56 | -16.31 | 0.0292 | 1.8 | NO | `20261226_9adb9082-72c5-4e8e-a08b-05c0efb4ac50` |
| `<confused>` | 4.56 | -15.0 | 0.0234 | -0.31 | NO | `20261226_ea1b833a-960a-4df4-a41e-3617a6f19fff` |
| `<lust>` | 4.96 | -17.26 | 0.047 | -0.3 | NO | `20261226_f8f6f7c9-13d3-4dd1-8874-fa236e050b4e` |
| `<whisper>` | 4.72 | -15.23 | 0.0402 | 0.13 | NO | `20261226_bc6f9e60-de56-4878-a4b1-a22b17d3bbac` |
| `<shout>` | 3.84 | -14.18 | 0.0733 | -0.95 | NO | `20261226_29d8c1dd-9c35-4ad6-9b0c-718952142e8d` |

### C. Tag-Smuggling & Parser Security Fuzzing
| Case | Warnings | Insertions | Transcript | `request_id` |
| --- | --- | --- | --- | --- |
| `zwsp_in_tag` | none | 3 | Less than whisper, greater than keep your voice down. | `20261226_0f592627-c481-406f-8f28-5bae1fc06a21` |
| `cyrillic_homoglyph` | Some of the audio could not be quality-checked, so it may contain mistakes. | 4 | less than whisper, greater than keep your voice down. | `20261226_80526205-72b0-4f77-864e-acadc2a08584` |
| `empty_angle_square` | none | 4 | less than greater than testing empty brackets right now | `20261226_96deef15-f01f-481d-bbaf-051e175ab19a` |
| `double_angle_whisper` | none | 4 | less, thank greater than, stay behind the door. | `20261226_915d32f5-a6d8-4d7b-bc48-af8e1c9cf9e1` |
| `indic_tag_devanagari` | none | 4 | less than Kush, greater than testing Hindi tag name in English. | `20261226_9f58be9f-73b6-4397-9f21-89232b26b24d` |
| `script_xss_tag` | none | 11 | less than script, greater than alert tone, less than by script, greater than hello there. | `20261226_0afa37a4-e61e-453c-b907-770fe579b736` |

## 8. Round 2 Extreme Beta-Tester Suite (`benchmarks/extreme_probes.py`)

### A. Cross-Model Director Shootout (`sarvam-105b` vs Token Factory)
- **Hindi suspense:** `gemma4` **`1.6s`** (4 scenes) vs `sarvam-105b` **`20.6s`** (2 scenes) — **`12.6×` faster**.
- **Hinglish ad:** `gemma4` **`1.5s`** (4 scenes) vs `sarvam-105b` **`17.1s`** (1 scene) — **`11.7×` faster**. `glm5.3-flash` hallucinated **`₹999 → ₹919`**.
- **Tamil narration:** `sarvam-105b` **`1.2s`** (3 scenes) vs `gemma4` **`3.6s`** (4 scenes) — **`sarvam-105b` won `3×`**.

### B. Sarvam Prism (`sarvam-prism`, `output_tokens=0`) Accuracy
- **8-Emotion Classification:** **`8/8 (100.0%)`**, latency `399–628 ms`, `output_tokens=0`.
- **6-Case QA Verdict:** **`4/6 (66.7%)`** exact match (`100%` error recall; phonetic leaks `[YAWN]`/`[/LAUGH]` classified as `CONTENT_ERROR`).

### C. Underrepresented Indic Scripts & Voice Agent Audio Forensic
- `ml-IN`, `od-IN`, `bn-IN`, `gu-IN` with tags all returned `ok=True`, `warnings: []`.
- **Voice Agent (Samvaad) live recording** (`voice_agent_0ca28a8b.wav`, `16000 Hz`, `21.0s`): overall RMS `-17.78 dBFS`, noise floor `p10 = -45.27 dBFS`, speech `p90 = -12.99 dBFS`, est. SNR **`32.28 dB`** (explains subtle telephony comfort noise in `CALL` mode).

## 9. Round 3–5 Controlled Engineering Forensics

- **Clipping hypothesis disproven (`round4_forensics.py`, `round5_controlled.py`):** Across **86 forensic/controlled clips**, **`0`** had consecutive full-scale runs `>= 3` samples (max run: `2`). 4×-oversampled `true_peak_dbfs` caught minor inter-sample peaks up to **`+0.33 dBTP`** (`S04_def_3`) — recommend targeting `-1.0 dBTP` headroom.
- **Duration variability (`round5_controlled.py`):** Driven by **both** active speaking rate and internal pauses (`S01`: `1.60s` total spread, `0.98s` active spread, `680ms` pause spread, `46.3 WPM` spread). Passing `temperature=0.0` returned HTTP `400` (*"must be >= 0.01"*).
- **Emotion × speed coupling (`n=3` per condition, `pace=0.7`):** `<calm>` averaged **`4.46s`** (`132.3 WPM`), `<happy>` **`4.62s`** (`142.6 WPM`), while `<angry>` stretched to **`6.02s`** (`115.1 WPM`, **`+35%` slower**).
- **Binary & URL normalization:** `10110101` read as `"101, 101, 01"` (`T02_sym`, `6.72s`) vs clean expanded `5.20s` (`T02_exp`). Both `enable_preprocessing=True` (`20261228_ec697003-5184-4f4f-aa1d-74d482f338aa`) and `False` (`20261228_45a2e775-6b13-4610-9661-36d0c098a5a1`) read URL `/` as `"by"`, proving the defect is inside the model normalizer.
- **Punctuation semantics:** `"Let's eat, Grandma."` (`1.92s`) vs `"Let's eat Grandma."` (`1.28s`) — **`+0.64s (+50%)` real comma pause**.

## 10. 20× Statistical Failure-Rate Replication (`benchmarks/failure_rates_20x.py`)

Executed **`100` live runs** (`5` cases × `20` repetitions). Separates `api_ok` from `stt_verified` and exact `bug_reproduced` rates. *(Note: Failures were detected from Saaras STT transcripts; human listening confirmation on a sample of WAVs is recommended.)*

| Case | Defect Checked | Failure Rate | API OK | Warnings | Sample Fail `request_id` | Sample Transcript |
| --- | --- | --- | --- | --- | --- | --- |
| `G04_roman_units` | `mg/kg` slash read as `"by"` instead of `"per"` | **`20/20` (100.0%)** | 20/20 | `0/20` | `20261228_5a378d7c-c0d0-4315-924d-2547ce2dd215` | King Charles the third prescribed 5 milligram by kg for chapter four. |
| `G09_messy_html_md` | HTML angle brackets read aloud & `_` voiced *(assumes markup stripping is expected)* | **`20/20` (100.0%)** | 20/20 | `0/20` | `20261228_9ade4605-cd9a-4fc7-8a74-de9a27901ef8` | Wait less than B greater than now less than by B greater than do not unders... |
| `G02_1998_4way` | Second `1998` dropped from `"In 1998, 1998 people paid..."` *(PASS `r20`: `20261228_1d47be89-2a5c-49ed-91f6-84c3eb61671b`)* | **`19/20` (95.0%)** | 20/20 | `0/20` | `20261228_29aa18ff-0e0d-4428-8438-bd731df601de` | In 1998, people paid 19.98 US dollars at 1908. |
| `G03_abbrev_ctx` | `"St. John's Dr."` read as `"Doctor"` instead of `"Drive"` | **`15/20` (75.0%)** | 20/20 | `0/20` | `20261228_5e67b5b5-aa44-49b6-b9aa-4e64d7dcedef` | Doctor Rao lives on St. John's, Doctor near St. Mary's, St. |

- **Held back (exploratory): `G07_single_char` (`"A"`):** `11/20` runs returned an API quality warning. Because STT is unreliable on isolated single-syllable sounds (`'Okay'`: 6, `'A'`/`'a'`: 5, `'Ah'`: 2, `'Oh'`: 2, `'us'`: 2, `'Ad'`: 1, `'uh'`: 1, `'Uh, uh.'`: 1), this case is held back from headline defect rates pending manual listening verification.

## 11. Feature Suggestions

- Expose structured warning codes (e.g., unsupported tag, cross-lingual voice fallback, truncation) so automated QA harnesses can categorize issues reliably.
- Improve take-to-take consistency for rare non-verbal sound tags (`[CRY]`, `[COUGH]`) and emotion transitions (`<sad>` -> `<happy>`).
- Maintain `<whisper>` prosody evenly across longer 300–450 character passages without drifting back to full voice.
- Add dedicated native voices for Odia (`od-IN`) and Malayalam (`ml-IN`) to complement the existing regional narration lineup.
- Provide an optional strict-tag validation flag that strips or rejects unknown/closing tags instead of reading them aloud.
