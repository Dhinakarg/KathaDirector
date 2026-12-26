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
