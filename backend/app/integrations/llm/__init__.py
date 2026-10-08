"""Replaceable chat and embedding interfaces; transport errors contain no provider bodies."""
from typing import Protocol


class ModelError(Exception):
    def __init__(self, code='AGENT_UNAVAILABLE'):
        self.code = code
        super().__init__(code)


class ChatProvider(Protocol):
    async def complete(self, messages, schema, tools=()): ...


class EmbeddingProvider(Protocol):
    name: str
    async def embed(self, text): ...
