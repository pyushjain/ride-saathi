from uuid import uuid4

from app.integrations.places.attributions import html_credits
from app.integrations.places.base import HTTPProvider


class OlaProvider(HTTPProvider):
    async def autocomplete(self, query, language, bias, limit):
        params = {"input": query, "language": language, "api_key": self.key}
        if bias:
            params.update(location=f"{bias[0]},{bias[1]}", radius=bias[2], strictbounds="true")
        data = await self.request(
            "GET",
            "https://api.olamaps.io/places/v1/autocomplete",
            params=params,
            headers={"X-Request-Id": str(uuid4())},
        )
        suggestions = []
        for p in data["predictions"]:
            geometry = p.get("geometry") or {}
            geometry = geometry.get("location") or {}
            address = p.get("description")
            place_id = p.get("place_id")
            latitude, longitude = geometry.get("lat"), geometry.get("lng")
            # Without a resolved coordinate/address the client cannot save this result;
            # do not return a prediction that requires a separate details request.
            if (
                not place_id
                or not isinstance(address, str)
                or not address.strip()
                or isinstance(latitude, bool)
                or not isinstance(latitude, (int, float))
                or isinstance(longitude, bool)
                or not isinstance(longitude, (int, float))
                or not -90 <= latitude <= 90
                or not -180 <= longitude <= 180
            ):
                continue
            structured = p.get("structured_formatting", {})
            suggestions.append(
                {
                    "provider": "ola",
                    "provider_place_id": place_id,
                    "primary_text": structured.get("main_text") or address,
                    "secondary_text": structured.get("secondary_text"),
                    "formatted_address": address.strip(),
                    "latitude": latitude,
                    "longitude": longitude,
                }
            )
        return {
            "provider": "ola",
            "suggestions": suggestions,
            "attributions": html_credits(data.get("html_attributions", [])),
        }

    async def text_search(self, query, language, bias):
        return await self.request('GET', 'https://api.olamaps.io/places/v1/textsearch',
            params={'input': query, 'language': language, 'location': f'{bias[0]},{bias[1]}',
                    'radius': 50000, 'api_key': self.key},
            headers={'X-Request-Id': str(uuid4())})

    async def destination_autocomplete(self, query, language, bias):
        # Voice destinations can be in another city. Bias by pickup without
        # imposing the strict local bounds used by the manual nearby search.
        return await self.request('GET', 'https://api.olamaps.io/places/v1/autocomplete',
            params={'input': query, 'language': language, 'location': f'{bias[0]},{bias[1]}',
                    'api_key': self.key},
            headers={'X-Request-Id': str(uuid4())})

    async def details(self, place_id, language):
        return await self.request('GET', 'https://api.olamaps.io/places/v1/details',
            params={'place_id': place_id, 'language': language, 'api_key': self.key},
            headers={'X-Request-Id': str(uuid4())})
