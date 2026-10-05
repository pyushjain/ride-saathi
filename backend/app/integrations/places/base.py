"""Shared upstream HTTP response and failure translation."""

from app.modules.places.errors import missing, unavailable, upstream


class HTTPProvider:
    def __init__(self, key, client):
        self.key, self.client = key, client

    async def request(self, method, url, **kwargs):
        if not self.key:
            raise unavailable()
        response = await self.client.request(method, url, **kwargs)
        if response.status_code in (401, 403, 429):
            raise unavailable()
        if response.status_code == 404:
            raise missing()
        if not response.is_success:
            raise upstream()
        data = response.json()
        if not isinstance(data, dict):
            raise upstream()
        status = data.get("status", "OK").upper()
        if status in ("OVER_QUERY_LIMIT", "REQUEST_DENIED", "OVER_DAILY_LIMIT"):
            raise unavailable()
        if status in ("NOT_FOUND",):
            raise missing()
        if status not in ("OK", "ZERO_RESULTS", "SUCCESS"):
            raise upstream()
        return data
