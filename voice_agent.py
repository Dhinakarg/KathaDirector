"""Server-side Sarvam Voice Agents (Samvaad) wrapper for KathaDirector.

Connects to the user's deployed `KathaDirector Pitch Assistant` Voice Agent
via `sarvam-conv-ai-sdk` (no PyAudio / portaudio dependency needed, so it runs
cleanly in cloud containers like Render).

Captures both live text/transcript replies AND streamed PCM audio chunks,
saving a playable WAV file and transcribing via Saaras STT when the agent
responds over voice-only (`InteractionType.CALL`).
"""

from __future__ import annotations

import asyncio
import base64
import io
import logging
import os
import time
import wave
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pydantic import SecretStr

load_dotenv()

logger = logging.getLogger(__name__)

DEFAULT_ORG_ID = "01a2a73d-4dd8-7cdd-8c57-89362531ee7a"
DEFAULT_WORKSPACE_ID = "01a2a73d-4dde-786b-a69c-8bdef34ec1fe"
DEFAULT_APP_ID = "Conversatio-b7f37eb9-5b0f"
TMP_AUDIO_DIR = Path(__file__).resolve().parent / "tmp_audio"


def get_voice_agent_config() -> dict[str, Any]:
    """Return non-secret Voice Agent metadata for the UI."""
    api_key = os.getenv("SARVAM_VOICE_AGENT_API_KEY") or os.getenv("SARVAM_API_KEY")
    return {
        "configured": bool(api_key),
        "org_id": os.getenv("SARVAM_VOICE_AGENT_ORG_ID", DEFAULT_ORG_ID),
        "workspace_id": os.getenv("SARVAM_VOICE_AGENT_WORKSPACE_ID", DEFAULT_WORKSPACE_ID),
        "app_id": os.getenv("SARVAM_VOICE_AGENT_APP_ID", DEFAULT_APP_ID),
    }


def _strip_wav_header(chunk: bytes) -> tuple[bytes, int | None]:
    """Strip a RIFF/WAV header from an individual chunk if present."""
    if chunk.startswith(b"RIFF") and len(chunk) > 44:
        try:
            with wave.open(io.BytesIO(chunk), "rb") as wf:
                return wf.readframes(wf.getnframes()), (wf.getframerate() or None)
        except Exception:
            return chunk[44:], None
    return chunk, None


def _save_pcm_as_wav(pcm_bytes: bytes, sample_rate: int = 16000) -> tuple[str | None, float]:
    """Wrap raw 16-bit mono PCM bytes into a playable WAV file in tmp_audio/."""
    if not pcm_bytes:
        return None, 0.0
    # Ensure even byte length for 16-bit PCM
    if len(pcm_bytes) % 2 == 1:
        pcm_bytes = pcm_bytes[:-1]
    if not pcm_bytes:
        return None, 0.0
    sr = int(sample_rate or 16000)
    duration_s = round(len(pcm_bytes) / (2 * sr), 2)
    TMP_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"voice_agent_{os.urandom(4).hex()}.wav"
    out_path = TMP_AUDIO_DIR / filename
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm_bytes)
    return filename, duration_s


def _measure_pcm_dbfs(pcm_bytes: bytes) -> float:
    """Return RMS energy in dBFS for 16-bit mono PCM bytes."""
    if not pcm_bytes or len(pcm_bytes) < 2:
        return -100.0
    import numpy as np

    samples = np.frombuffer(pcm_bytes[: len(pcm_bytes) - (len(pcm_bytes) % 2)], dtype=np.int16).astype(np.float32)
    if samples.size == 0:
        return -100.0
    rms = float(np.sqrt(np.mean((samples / 32768.0) ** 2)))
    if rms <= 1e-7:
        return -100.0
    return round(20.0 * float(np.log10(rms)), 1)


def _text_to_pcm16k(text: str) -> bytes:
    """Synthesize text via Sarvam TTS and return raw 16 kHz mono int16 PCM bytes."""
    import numpy as np

    from tts_client import synthesize_clip

    TMP_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    tmp_wav = TMP_AUDIO_DIR / f"va_prompt_{os.urandom(3).hex()}.wav"
    res = synthesize_clip(
        text=text[:300],
        language_code="en-IN",
        speaker="aparna_en_companion",
        out_path=str(tmp_wav),
    )
    if not res.get("ok") or not tmp_wav.exists():
        return b""
    try:
        with wave.open(str(tmp_wav), "rb") as wf:
            src_sr = wf.getframerate() or 16000
            n_ch = wf.getnchannels() or 1
            raw = wf.readframes(wf.getnframes())
    finally:
        try:
            tmp_wav.unlink(missing_ok=True)
        except Exception:
            pass

    samples = np.frombuffer(raw[: len(raw) - (len(raw) % 2)], dtype=np.int16).astype(np.float32)
    if n_ch > 1 and samples.size >= n_ch:
        samples = samples.reshape(-1, n_ch).mean(axis=1)
    if src_sr != 16000 and samples.size > 1:
        target_len = int(round(samples.size * 16000 / src_sr))
        x_old = np.linspace(0.0, 1.0, num=samples.size, endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
        samples = np.interp(x_new, x_old, samples)
    return np.clip(samples, -32768, 32767).astype(np.int16).tobytes()


def _transcribe_wav(wav_path: Path) -> tuple[str, str | None]:
    """Best-effort Saaras STT transcription for voice-only agent replies."""
    if not os.getenv("SARVAM_API_KEY"):
        return "", "SARVAM_API_KEY not set"
    try:
        from qa_checker import check_audio

        qa = check_audio(wav_path=str(wav_path), original_text="", language_code="en-IN")
        return str(qa.get("transcript") or "").strip(), qa.get("error")
    except Exception as exc:
        logger.warning("Saaras transcription of Voice Agent audio failed: %s", exc)
        return "", f"{type(exc).__name__}: {exc}"


async def run_pitch_agent_turn(
    user_message: str,
    user_name: str = "creator",
    timeout_s: float = 18.0,
) -> dict[str, Any]:
    """Send one pitch turn to the KathaDirector Voice Agent and collect text + audio."""
    text = (user_message or "").strip()
    if not text:
        return {"ok": False, "error": "Please enter a story pitch message."}

    api_key = os.getenv("SARVAM_VOICE_AGENT_API_KEY") or os.getenv("SARVAM_API_KEY")
    if not api_key:
        return {
            "ok": False,
            "error": "Set SARVAM_VOICE_AGENT_API_KEY in Render environment variables.",
        }

    cfg_meta = get_voice_agent_config()
    t0 = time.perf_counter()

    try:
        from sarvam_conv_ai_sdk import (
            AsyncSamvaadAgent,
            InteractionConfig,
            InteractionType,
            Role,
        )
        from sarvam_conv_ai_sdk.messages.config import UserIdentifierType

        greeting_parts: list[str] = []
        reply_parts: list[str] = []
        transcript_bot_parts: list[str] = []
        greeting_audio = bytearray()
        reply_audio = bytearray()
        audio_chunks = 0
        detected_sr = 16000
        last_audio_ts = 0.0

        sent_user_msg = asyncio.Event()
        got_greeting = asyncio.Event()
        done_event = asyncio.Event()

        async def _on_text(msg: Any) -> None:
            content = str(getattr(msg, "text", None) or getattr(msg, "content", None) or "").strip()
            msg_type = type(msg).__name__
            status = str(getattr(msg, "status", "") or "").lower()
            if content:
                if not sent_user_msg.is_set():
                    greeting_parts.append(content)
                    got_greeting.set()
                else:
                    reply_parts.append(content)
            if sent_user_msg.is_set() and (reply_parts or transcript_bot_parts):
                if msg_type == "ServerTextMsg" or "end" in status or "final" in status or "complete" in status:
                    done_event.set()

        async def _on_transcript(msg: Any) -> None:
            role = getattr(msg, "role", None)
            content = str(getattr(msg, "content", None) or getattr(msg, "text", None) or "").strip()
            if not content or role == Role.USER:
                return
            if not sent_user_msg.is_set():
                greeting_parts.append(content)
                got_greeting.set()
            else:
                transcript_bot_parts.append(content)
                done_event.set()

        async def _on_audio(msg: Any) -> None:
            nonlocal audio_chunks, detected_sr, last_audio_ts
            audio_chunks += 1
            sr = getattr(msg, "sample_rate", None)
            if isinstance(sr, int) and sr > 0:
                detected_sr = sr
            elif sr is not None and hasattr(sr, "value") and isinstance(sr.value, int):
                detected_sr = sr.value
            b64 = getattr(msg, "audio_base64", "") or ""
            if b64:
                try:
                    raw = base64.b64decode(b64)
                    pcm, hdr_sr = _strip_wav_header(raw)
                    if hdr_sr:
                        detected_sr = hdr_sr
                    chunk_db = _measure_pcm_dbfs(pcm)
                    if chunk_db > -55.0:
                        last_audio_ts = time.monotonic()
                    if not sent_user_msg.is_set():
                        greeting_audio.extend(pcm)
                        if chunk_db > -55.0:
                            got_greeting.set()
                    else:
                        reply_audio.extend(pcm)
                except Exception:
                    pass

        version_env = os.getenv("SARVAM_VOICE_AGENT_VERSION", "").strip()
        version_val = int(version_env) if version_env.isdigit() else None
        interaction_env = os.getenv("SARVAM_VOICE_AGENT_INTERACTION_TYPE", "call").strip().lower()
        interaction_type = InteractionType.CHAT if interaction_env == "chat" else InteractionType.CALL

        config_kwargs: dict[str, Any] = {
            "org_id": cfg_meta["org_id"],
            "workspace_id": cfg_meta["workspace_id"],
            "app_id": cfg_meta["app_id"],
            "user_identifier_type": UserIdentifierType.CUSTOM,
            "user_identifier": user_name or "demo_user",
            "interaction_type": interaction_type,
            "sample_rate": 16000,
            "agent_variables": {"call_summary": "", "user_name": user_name or "creator"},
        }
        if version_val is not None:
            config_kwargs["version"] = version_val

        config = InteractionConfig(**config_kwargs)

        # In CALL mode, synthesize the pitch into 16 kHz PCM so the Voice Agent hears real speech
        voice_note_pcm = b""
        if interaction_type == InteractionType.CALL and os.getenv("SARVAM_API_KEY"):
            voice_note_pcm = await asyncio.to_thread(_text_to_pcm16k, text)

        agent = AsyncSamvaadAgent(
            api_key=SecretStr(api_key),
            config=config,
            text_callback=_on_text,
            transcript_callback=_on_transcript,
            audio_callback=_on_audio,
        )
        await agent.start()
        try:
            await asyncio.wait_for(agent.wait_for_connect(), timeout=8.0)
            # Briefly wait for opening greeting (max 1.5s)
            try:
                await asyncio.wait_for(got_greeting.wait(), timeout=1.5)
            except asyncio.TimeoutError:
                pass

            sent_user_msg.set()
            if voice_note_pcm:
                # Stream 100ms PCM16 chunks at 16 kHz + 1.5s trailing silence to trigger VAD end-of-turn
                chunk_size = 3200
                for i in range(0, len(voice_note_pcm), chunk_size):
                    await agent.send_audio(voice_note_pcm[i : i + chunk_size])
                    await asyncio.sleep(0.08)
                for _ in range(15):
                    await agent.send_audio(b"\x00" * chunk_size)
                    await asyncio.sleep(0.08)
            else:
                await agent.send_text(text)

            deadline = time.monotonic() + timeout_s
            while time.monotonic() < deadline and not done_event.is_set():
                await asyncio.sleep(0.25)
                # Once we've heard real non-silent reply audio and it's quiet for 1.8s, stop early
                if last_audio_ts > 0 and (time.monotonic() - last_audio_ts) > 1.8:
                    break
        finally:
            try:
                await agent.stop()
            except Exception:
                pass

        audio_bytes = bytes(reply_audio or greeting_audio)
        rms_db = _measure_pcm_dbfs(audio_bytes)
        wav_filename, duration_s = _save_pcm_as_wav(audio_bytes, sample_rate=detected_sr)
        audio_url = f"/api/audio/tmp/{wav_filename}" if wav_filename else None

        chosen = transcript_bot_parts or reply_parts or greeting_parts
        reply = " ".join(p.strip() for p in chosen if p.strip()).strip()
        stt_error = None
        if not reply and wav_filename and rms_db > -60.0:
            reply, stt_error = await asyncio.to_thread(_transcribe_wav, TMP_AUDIO_DIR / wav_filename)

        latency_ms = round((time.perf_counter() - t0) * 1000)
        ok = bool(reply or (audio_url and rms_db > -60.0))
        err = None
        if not ok:
            if rms_db <= -60.0:
                err = (
                    f"Voice Agent sent {duration_s}s of digital silence (rms={rms_db} dBFS, {audio_chunks} chunks). "
                    "In CALL mode it streams silence while waiting for caller audio; try setting "
                    "SARVAM_VOICE_AGENT_INTERACTION_TYPE=chat in Render if your agent supports text chat."
                )
            else:
                err = stt_error or f"No reply received (audio_chunks={audio_chunks})."
        return {
            "ok": ok,
            "reply": reply or None,
            "audio_url": audio_url if rms_db > -60.0 else None,
            "duration_s": duration_s,
            "rms_db": rms_db,
            "sample_rate": detected_sr,
            "app_id": cfg_meta["app_id"],
            "interaction_id": agent.get_interaction_id(),
            "latency_ms": latency_ms,
            "audio_chunks": audio_chunks,
            "error": err,
        }
    except Exception as exc:
        logger.warning("Sarvam Voice Agent turn failed: %s", exc)
        err_msg = f"{type(exc).__name__}: {exc}"
        if "404" in err_msg:
            err_msg += " (Make sure a version of the agent is Committed in Sarvam Voice Agents, or set SARVAM_VOICE_AGENT_VERSION.)"
        return {
            "ok": False,
            "app_id": cfg_meta["app_id"],
            "latency_ms": round((time.perf_counter() - t0) * 1000),
            "error": err_msg,
        }
