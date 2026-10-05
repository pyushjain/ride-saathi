from typing import Protocol


class PlacesProvider(Protocol):
    async def autocomplete(self, query, language, bias, limit): ...
