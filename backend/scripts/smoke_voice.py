"""Opt-in real Daily/Pipecat audio check. Creates a short-lived, paid provider room.

Run from backend: doppler run --no-fallback -- uv run --extra voice python scripts/smoke_voice.py
No real user identity, location, credentials, or audio is printed or saved.
"""

import asyncio
import os
import sys
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402

from app.core.request_logging import configure_request_logging  # noqa: E402
from app.db.base import now  # noqa: E402
from app.integrations.daily import DailyClient  # noqa: E402
from app.integrations.http_logging import LoggingTransport  # noqa: E402
from app.voice_worker.process import BotProcess  # noqa: E402


async def observe(bot):
    seen = set()
    while not {"ready", "user_joined", "audio_received"} <= seen:
        event = await bot.event()
        if event == "failed":
            print("Sanitized bot diagnostic:", bot.failure)
            raise RuntimeError("Smoke participant failed")
        if event:
            seen.add(event)
    return seen


async def main():
    configure_request_logging()
    key = os.environ.get("DAILY_API_KEY")
    if not key:
        raise SystemExit("DAILY_API_KEY is required")
    session_id = uuid4()
    room = "rs-smoke-" + session_id.hex
    expiry = now() + timedelta(minutes=2)
    participants, heartbeat = [], None
    context = {
        "session_id": str(session_id),
        "user_id": str(uuid4()),
        "language": "en",
        "location": {
            "latitude": 0.0,
            "longitude": 0.0,
            "accuracy_m": 1.0,
            "captured_at": now().isoformat(),
        },
    }
    async with httpx.AsyncClient(transport=LoggingTransport(), follow_redirects=False) as http:
        daily = DailyClient(key, http)
        try:
            url = await daily.ensure_room(room, expiry)
            for role in ("bot", "user"):
                token = await daily.token(room, expiry, role + "-" + session_id.hex)
                participants.append(
                    await BotProcess.start(
                        {
                            "room_url": url,
                            "token": token,
                            "context": context,
                            "smoke_mode": True,
                            "smoke_client": role == "user",
                        }
                    )
                )

            async def ping():
                while True:
                    await asyncio.sleep(5)
                    for participant in participants:
                        # Initial participant events can precede remote audio
                        # subscription. Retry the tone after both joins settle.
                        await participant.send({"command": "smoke_tone"})

            heartbeat = asyncio.create_task(ping())
            await asyncio.wait_for(asyncio.gather(*(observe(bot) for bot in participants)), 45)
            print("PASS: both private-room participants joined and received audio.")
        finally:
            if heartbeat:
                heartbeat.cancel()
                await asyncio.gather(heartbeat, return_exceptions=True)
            for participant in participants:
                await participant.stop()
            await daily.cleanup(room, [role + "-" + session_id.hex for role in ("bot", "user")])
            print("Daily smoke room cleanup completed.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as error:
        print(
            "FAIL: " + type(error).__name__ + "; provider/credential details suppressed.",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
