from app.integrations.places.ola import OlaProvider
from app.modules.places.provider import PlacesProvider


def create_providers(settings, client) -> dict[str, PlacesProvider]:
    return {
        "ola": OlaProvider(settings.ola_key, client),
    }
