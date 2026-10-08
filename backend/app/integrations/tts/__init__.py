"""Streaming synthesis boundary; audio is 24 kHz mono signed PCM16."""
from collections.abc import AsyncIterator
from typing import Protocol


class TTSError(Exception):
    def __init__(self, code='TTS_UNAVAILABLE'):
        self.code = code
        super().__init__(code)


class TTSProvider(Protocol):
    name: str
    def stream(self, text: str, language: str, code: str) -> AsyncIterator[bytes]: ...
