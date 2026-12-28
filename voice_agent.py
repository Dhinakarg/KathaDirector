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
        )
        from sarvam_conv_ai_sdk.messages.config import UserIdentifierType

        reply_parts: list[str] = []
        done_event = asyncio.Event()
        got_greeting = asyncio.Event()

        async def _on_text(msg: Any) -> None:
            content = getattr(msg, "text", None) or getattr(msg, "content", None) or ""
            msg_type = type(msg).__name__
            if content:
                if not got_greeting.is_set():
                    got_greeting.set()
                else:
                    reply_parts.append(str(content))
            if msg_type == "ServerTextMsg" and got_greeting.is_set() and reply_parts:
                done_event.set()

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
        )
        await agent.start()
        try:
            await asyncio.wait_for(agent.wait_for_connect(), timeout=8.0)
            # Briefly wait for the agent's opening greeting so our reply capture is clean
            try:
                await asyncio.wait_for(got_greeting.wait(), timeout=3.0)
            except asyncio.TimeoutError:
                got_greeting.set()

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

        reply = " ".join(p.strip() for p in reply_parts if p.strip()).strip()
        latency_ms = round((time.perf_counter() - t0) * 1000)
        return {
            "ok": bool(reply),
            "reply": reply or None,
            "app_id": cfg_meta["app_id"],
            "interaction_id": agent.get_interaction_id(),
            "latency_ms": latency_ms,
            "error": None if reply else "No reply received from Voice Agent.",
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
