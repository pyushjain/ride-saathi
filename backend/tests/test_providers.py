import asyncio

import httpx
import pytest

from app.core.errors import ApiError
from app.integrations.places.ola import OlaProvider
from app.modules.places.service import lookup


def run(payload, status=200, bias=(17, 78, 50000)):
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(status, json=payload)

    async def invoke():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            adapter = OlaProvider("key", client)
            return await lookup(
                {"ola": adapter}, "ola", 5, query="Hyderabad", language="te", bias=bias, limit=2
            )

    return asyncio.run(invoke()), requests


def test_ola_normalization_and_radius():
    response, requests = run(
        {
            "status": "OK",
            "predictions": [
                {
                    "place_id": "id",
                    "description": "Hyderabad, India",
                    "structured_formatting": {"main_text": "Hyderabad", "secondary_text": "India"},
                    "geometry": {"location": {"lat": 17, "lng": 78}},
                }
            ],
            "html_attributions": ['<a href="https://example.com">Credit</a>'],
        }
    )
    assert response.suggestions[0].provider == "ola"
    assert response.suggestions[0].latitude == 17
    assert response.suggestions[0].formatted_address == "Hyderabad, India"
    assert response.attributions[0].text == "Credit"
    assert requests[0].url.params["location"] == "17,78"
    assert requests[0].url.params["radius"] == "50000"
    assert requests[0].url.params["strictbounds"] == "true"
    assert "components" not in requests[0].url.params
    assert "sessiontoken" not in requests[0].url.params


@pytest.mark.parametrize(
    "status,code",
    [
        (429, "PLACES_UNAVAILABLE"),
        (403, "PLACES_UNAVAILABLE"),
        (500, "PLACES_UPSTREAM_ERROR"),
        (404, "PLACE_NOT_FOUND"),
    ],
)
def test_status_mapping(status, code):
    with pytest.raises(ApiError) as error:
        run({}, status=status)
    assert error.value.code == code


def test_total_deadline_and_disabled():
    class Slow:
        async def autocomplete(self, **kwargs):
            await asyncio.sleep(1)

    with pytest.raises(ApiError) as error:
        asyncio.run(
            lookup({"ola": Slow()}, "ola", 0.001, query="abc", language="en", bias=None, limit=5)
        )
    assert error.value.code == "PLACES_TIMEOUT"
    with pytest.raises(ApiError) as error:
        asyncio.run(lookup({}, "ola", 5, query="abc", language="en", bias=None, limit=5))
    assert error.value.code == "PLACES_UNAVAILABLE"


def test_ola_without_coordinates_uses_text_search():
    async def invoke():
        def handle(request):
            assert not {"location", "radius", "strictbounds"} & set(request.url.params)
            return httpx.Response(200, json={"predictions": []})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            return await OlaProvider("key", client).autocomplete("abc", "en", None, 5)

    assert asyncio.run(invoke())["suggestions"] == []


def test_ola_lowercase_zero_results_is_success():
    # The public contract defines an empty autocomplete result as 200, not 404.
    response, _ = run({"status": "zero_results", "predictions": []})
    assert response.suggestions == []


def test_only_ola_registered(monkeypatch):
    from app.core.config import Settings
    from app.integrations.places.registry import create_providers

    monkeypatch.setenv("PLACES_PROVIDER", "google")
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "unused")
    providers = create_providers(Settings(ola_key="ola-key"), None)
    assert set(providers) == {"ola"}
    assert providers["ola"].key == "ola-key"
