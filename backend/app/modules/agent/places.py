"""Normalize map results to opaque server references and validated coordinates."""

import hashlib

from app.integrations.places.attributions import html_credits
from app.modules.agent.schemas import Candidate


def candidate(data, attributions=(), ref=None):
    location = data.get('geometry', {}).get('location', {})
    place_id = data.get('place_id')
    return Candidate(ref=ref or 'ola-' + hashlib.sha256(str(place_id).encode()).hexdigest()[:24],
        provider='ola', provider_place_id=place_id,
        name=data.get('name') or (data.get('structured_formatting') or {}).get('main_text'),
        formatted_address=data.get('formatted_address') or data.get('description'), latitude=location.get('lat'),
        longitude=location.get('lng'), attributions=list(attributions))


class AgentPlaces:
    def __init__(self, provider):
        self.provider = provider

    async def search(self, query, location, language):
        data = await self.provider.text_search(query, language,
            (location['latitude'], location['longitude']))
        if not data.get('predictions', data.get('results', [])):
            data = await self.provider.destination_autocomplete(query, language,
                (location['latitude'], location['longitude']))
        results, seen = [], set()
        credits = html_credits(data.get('html_attributions', []))
        for item in data.get('predictions', data.get('results', [])):
            try:
                row = candidate(item, credits)
            except (ValueError, TypeError, AttributeError):
                continue
            if row.provider_place_id not in seen:
                results.append(row)
                seen.add(row.provider_place_id)
        # Autocomplete can rank an airport containing a city name above the
        # city itself. Keep exact destination names visible before truncating.
        results.sort(key=lambda row: row.name.casefold().strip() != query.casefold().strip())
        return results[:5]

    async def details(self, place, language):
        data = await self.provider.details(place.provider_place_id, language)
        result = data.get('result')
        row = candidate(result, html_credits(data.get('html_attributions', [])), place.ref)
        if row.provider_place_id != place.provider_place_id:
            raise ValueError('Provider returned a different place')
        return row.model_copy(update={'resolved': True})
