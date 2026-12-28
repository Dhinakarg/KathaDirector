"""Server-side Sarvam Voice Agents (Samvaad) wrapper for KathaDirector.

Connects to the user's deployed `KathaDirector Pitch Assistant` Voice Agent
via `sarvam-conv-ai-sdk` (no PyAudio / portaudio dependency needed, so it runs
cleanly in cloud containers like Render).

Env vars:
  SARVAM_VOICE_AGENT_API_KEY  (preferred; falls back to SARVAM_API_KEY)
  SARVAM_VOICE_AGENT_ORG_ID
  SARVAM_VOICE_AGENT_WORKSPACE_ID
  SARVAM_VOICE_AGENT_APP_ID
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from typing import Any

from dotenv import load_dotenv
from pydantic import SecretStr

load_dotenv()

logger = logging.getLogger(__name__)

DEFAULT_ORG_ID = "01a2a73d-4dd8-7cdd-8c57-89362531ee7a"
DEFAULT_WORKSPACE_ID = "01a2a73d-4dde-786b-a69c-8bdef34ec1fe"
DEFAULT_APP_ID = "Conversatio-b7f37eb9-5b0f"


def get_voice_agent_config() -> dict[str, Any]:
    """Return non-secret Voice Agent metadata for the UI."""
    api_key = os.getenv("SARVAM_VOICE_AGENT_API_KEY") or os.getenv("SARVAM_API_KEY")
    return {
        "configured": bool(api_key),
        "org_id": os.getenv("SARVAM_VOICE_AGENT_ORG_ID", DEFAULT_ORG_ID),
        "workspace_id": os.getenv("SARVAM_VOICE_AGENT_WORKSPACE_ID", DEFAULT_WORKSPACE_ID),
        "app_id": os.getenv("SARVAM_VOICE_AGENT_APP_ID", DEFAULT_APP_ID),
    }


async def run_pitch_agent_turn(
    user_message: str,
    user_name: str = "creator",
    timeout_s: float = 20.0,
) -> dict[str, Any]:
    """Send one pitch turn to the KathaDirector Voice Agent and collect its reply."""
    text = (user_message or "").strip()
    if not text:
        return {"ok": False, "error": "Please enter a story pitch message."}

    api_key = os.getenv("SARVAM_VOICE_AGENT_API_KEY") or os.getenv("SARVAM_API_KEY")
    if not api_key:
        return {
            "ok": False,
            "error": "Set SARVAM_VOICE_AGENT_API_KEY (or SARVAM_API_KEY) to talk to the Voice Agent.",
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
        audio_chunks = 0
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
            if not content:
                return
            if role == Role.USER:
                return
            if not sent_user_msg.is_set():
                greeting_parts.append(content)
                got_greeting.set()
            else:
                transcript_bot_parts.append(content)
                done_event.set()

        async def _on_audio(_: Any) -> None:
            nonlocal audio_chunks
            audio_chunks += 1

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
            # Briefly wait for opening greeting (if any) before sending our pitch
            try:
                await asyncio.wait_for(got_greeting.wait(), timeout=2.5)
            except asyncio.TimeoutError:
                pass

            sent_user_msg.set()
            await agent.send_text(text)
            try:
                await asyncio.wait_for(done_event.wait(), timeout=timeout_s)
            except asyncio.TimeoutError:
                pass
        finally:
            try:
                await agent.stop()
            except Exception:
                pass

        chosen = transcript_bot_parts or reply_parts or greeting_parts
        reply = " ".join(p.strip() for p in chosen if p.strip()).strip()
        latency_ms = round((time.perf_counter() - t0) * 1000)
        return {
            "ok": bool(reply),
            "reply": reply or None,
            "app_id": cfg_meta["app_id"],
            "interaction_id": agent.get_interaction_id(),
            "latency_ms": latency_ms,
            "audio_chunks": audio_chunks,
            "error": (
                None
                if reply
                else f"No text reply received (audio_chunks={audio_chunks}, interaction_type={interaction_type.value})."
            ),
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
