"""Bounded Daily REST operations. No credentials or provider bodies enter errors."""

import asyncio
from urllib.parse import urlsplit

import httpx

from app.db.base import now


class DailyError(Exception):
    def __init__(self, retryable=True):
        super().__init__("Daily operation failed")
        self.retryable = retryable


class DailyClient:
    def __init__(self, key, client):
        self.key, self.client = key, client

    async def request(self, method, path, body=None, *, missing_ok=False):
        try:
            # Bound the whole call, including a response that trickles past HTTPX read timeouts.
            async with asyncio.timeout(5):
                response = await self.client.request(
                    method,
                    "https://api.daily.co/v1" + path,
                    headers={"Authorization": "Bearer " + self.key},
                    json=body,
                    timeout=5,
                )
        except (httpx.HTTPError, TimeoutError):
            raise DailyError() from None
        if response.status_code == 404 and missing_ok:
            return None
        if response.status_code >= 300:
            raise DailyError(
                response.status_code in (408, 409, 429) or response.status_code >= 500
            )
        try:
            value = response.json()
            if not isinstance(value, dict):
                raise ValueError()
            return value
        except ValueError:
            raise DailyError() from None

    @staticmethod
    def room_url(room, name, expires_at):
        url = room.get("url", "")
        try:
            parsed = urlsplit(url) if isinstance(url, str) else None
            port = parsed.port if parsed else None
        except ValueError:
            raise DailyError(False) from None
        # Recovered rooms must match this session before their URL reaches a client or bot.
        config = room.get("config", {})
        if (
            room.get("name") != name
            or room.get("privacy") != "private"
            or not isinstance(config, dict)
            or config.get("exp") != int(expires_at.timestamp())
            or parsed is None
            or parsed.scheme != "https"
            or not parsed.hostname
            or not parsed.hostname.endswith(".daily.co")
            or parsed.username
            or parsed.password
            or port not in (None, 443)
            or parsed.path != "/" + name
            or parsed.query
            or parsed.fragment
        ):
            raise DailyError(False)
        return url

    async def ensure_room(self, name, expires_at):
        room = await self.request("GET", "/rooms/" + name, missing_ok=True)
        if room is None:
            try:
                room = await self.request(
                    "POST",
                    "/rooms",
                    {
                        "name": name,
                        "privacy": "private",
                        "properties": {
                            "exp": int(expires_at.timestamp()),
                            "eject_at_room_exp": True,
                            "max_participants": 2,
                            "enforce_unique_user_ids": True,
                            "enable_knocking": False,
                            "enable_screenshare": False,
                            "start_video_off": True,
                            "enable_chat": False,
                            "enable_recording": False,
                            "permissions": {"canSend": ["audio"], "canAdmin": False},
                        },
                    },
                )
            except DailyError as error:
                # Creation may have succeeded even if its response was lost.
                room = await self.request("GET", "/rooms/" + name, missing_ok=True)
                if room is None:
                    raise error
        return self.room_url(room, name, expires_at)

    async def token(self, name, expires_at, identity):
        # Both roles get room-scoped, audio-only access without owner privileges.
        data = await self.request(
            "POST",
            "/meeting-tokens",
            {
                "properties": {
                    "room_name": name,
                    "exp": int(expires_at.timestamp()),
                    "eject_at_token_exp": True,
                    "is_owner": False,
                    "user_id": identity,
                    "enable_screenshare": False,
                    "start_video_off": True,
                    "start_cloud_recording": False,
                    "auto_start_transcription": False,
                    "permissions": {"canSend": ["audio"], "canAdmin": False},
                }
            },
        )
        token = data.get("token")
        if not isinstance(token, str) or not token or len(token) > 16384:
            raise DailyError()
        return token

    async def cleanup(self, name, identities):
        room = await self.request("GET", "/rooms/" + name, missing_ok=True)
        if room is None:
            return
        # Close admission first: a 404 from eject can mean there is no active call,
        # and a participant must not start a new call between eject and deletion.
        config = room.get("config")
        current_expiry = config.get("exp") if isinstance(config, dict) else None
        if not isinstance(current_expiry, int):
            raise DailyError(False)
        if current_expiry > now().timestamp():
            # Daily rejects an expiry in the past. Use a short future deadline,
            # never extend the original, then wait until admission is closed.
            close_at = min(current_expiry, int(now().timestamp()) + 3)
            await self.request(
                "POST",
                "/rooms/" + name,
                {"properties": {"exp": close_at, "eject_at_room_exp": True}},
                missing_ok=True,
            )
            await asyncio.sleep(max(0, close_at - now().timestamp()) + 0.25)
        presence = await self.request(
            "GET", "/rooms/" + name + "/presence", missing_ok=True
        )
        if presence is not None:
            count = presence.get("total_count")
            if type(count) is not int or count < 0:
                raise DailyError()
            if count:
                # Ejection applies to an active meeting. Expiry or the bot leaving
                # may have emptied it already. A last participant can also leave
                # between this snapshot and eject; tolerate that 404 as before.
                await self.request(
                    "POST",
                    "/rooms/" + name + "/eject",
                    {"user_ids": identities, "ban": True},
                    missing_ok=True,
                )
        await self.request("DELETE", "/rooms/" + name, missing_ok=True)
