"""Provider-independent streaming recognition contracts."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True)
class RecognitionEvent:
    turn_id: UUID
    generation: UUID
    result_id: str
    text: str
    final: bool
    offset_ms: int = 0
    duration_ms: int = 0
    confidence: float | None = None


class SpeechError(Exception):
    def __init__(self, code="STT_UNAVAILABLE", *, fatal=False):
        super().__init__(code)
        self.code, self.fatal = code, fatal


class StreamingRecognition(Protocol):
    async def start(self) -> None: ...
    async def write_audio(self, pcm: bytes) -> None: ...
    async def finish_input(self) -> None: ...
    async def cancel(self) -> None: ...


class SpeechProvider(Protocol):
    name: str

    def create(
        self, turn_id: UUID, generation: UUID, language: str,
        on_result: Callable[[RecognitionEvent], None],
    ) -> StreamingRecognition: ...
