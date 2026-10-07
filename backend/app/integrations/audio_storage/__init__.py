"""Object storage is independent of capture, encoding, and speech providers."""

from typing import Protocol


class StorageError(Exception):
    def __init__(self, retryable=True):
        super().__init__("Audio storage failed")
        self.retryable = retryable


class AudioObjectStore(Protocol):
    name: str
    bucket: str

    async def upload(self, key: str, audio: bytes) -> None: ...
    async def delete(self, key: str) -> None: ...
