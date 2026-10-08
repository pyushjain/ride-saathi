"""Provider-independent, bounded user turns. No DB or storage call gates handoff."""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from time import monotonic
from uuid import UUID, uuid4

from app.db.base import now
from app.db.models.voice_turn import TURN_TERMINAL
from app.integrations.audio_storage import StorageError
from app.integrations.speech import SpeechError
from app.modules.voice.turns import TurnSnapshot
from app.voice_worker.encoding import encode_opus

PCM_BYTES_PER_SECOND = 32000
PRE_ROLL_BYTES = 9600
MAX_AUDIO_BYTES = 60 * PCM_BYTES_PER_SECOND + PRE_ROLL_BYTES


@dataclass(frozen=True)
class FinalizedUserTurn:
    id: UUID
    session_id: UUID
    sequence: int
    transcript: str
    language: str
    started_at: datetime
    ended_at: datetime
    context: object


class FinalTurnSink:
    """Replace consume() with the LLM processor; no inference runs in this milestone."""

    async def consume(self, turn: FinalizedUserTurn):
        pass


@dataclass
class ActiveTurn:
    snapshot: TurnSnapshot
    generation: UUID = field(default_factory=uuid4)
    pcm: bytearray = field(default_factory=bytearray)
    chunks: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=512))
    results: dict = field(default_factory=dict)
    partial: str = ""
    event_revision: int = 0
    last_partial_at: float = 0
    began: float = field(default_factory=monotonic)
    closed_at: float | None = None
    recognizer: object = None
    recognition_task: object = None
    limit_task: object = None
    final_deadline: object = None
    delivered: bool = False


class TurnManager:
    def __init__(self, context, speech, storage, emit, persist, metric, *, sink=None,
                 encoder=encode_opus, final_timeout=5, max_seconds=60, retry_seconds=30, allocate=None):
        self.context, self.speech, self.storage = context, speech, storage
        self.emit, self.persist, self.metric = emit, persist, metric
        self.sink, self.encoder = sink or FinalTurnSink(), encoder
        self.final_timeout, self.max_seconds, self.retry_seconds = final_timeout, max_seconds, retry_seconds
        self.active = None
        self.turns = {}
        self.allocate = allocate
        self.sequence = 0
        self.next_delivery = 1
        self.preroll = bytearray()
        self.rearm = False
        self.accepting = True
        self.stopped = False
        self.pending = {}
        self.audio_tasks = set()
        self.audio_bytes = 0
        self.tasks = set()
        self.delivery_lock = asyncio.Lock()

    def spawn(self, coroutine):
        task = asyncio.create_task(coroutine)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return task

    def _event(self, turn, kind, **fields):
        turn.event_revision += 1
        s = turn.snapshot
        self.emit(kind, session_id=s.session_id, turn_id=s.id, sequence=s.sequence,
                  revision=turn.event_revision, **fields)

    def _snapshot(self, turn):
        turn.snapshot.revision += 1
        data = turn.snapshot.model_dump(mode="json")
        self.pending[turn.snapshot.id] = turn.snapshot.revision
        self.persist(data)
        self.metric("metadata_queue_depth", len(self.pending))

    def acknowledge(self, turn_id, revision, success):
        turn_id = UUID(str(turn_id))
        turn = next((t for t in self.turns.values() if t.snapshot.id == turn_id), None)
        if self.pending.get(turn_id, revision + 1) <= revision:
            self.pending.pop(turn_id, None)
        if turn:
            status = "PENDING" if turn_id in self.pending else ("SAVED" if success else "FAILED")
            self._event(turn, "turn.persistence", transcript_status=status,
                        snapshot_revision=revision, audio_status=turn.snapshot.audio_status)

    def feed(self, pcm, speaking):
        """Called in audio order after VAD has classified this frame; never awaits I/O."""
        if self.stopped or not self.accepting:
            return
        if self.rearm:
            if not speaking:
                self.rearm = False
            self.preroll.clear()
            return
        if self.active is None:
            self.preroll.extend(pcm)
            del self.preroll[:-PRE_ROLL_BYTES]
            if not speaking:
                return
            waiting = sum(t.snapshot.state == "WAITING_FOR_FINAL_TRANSCRIPT" for t in self.turns.values())
            if waiting >= 2 or len(self.pending) >= 64:
                self.emit("turn.failed", session_id=self.context.session_id,
                          code="TURN_BUSY" if waiting >= 2 else "PERSISTENCE_UNAVAILABLE", retryable=True)
                self.rearm = True
                self.preroll.clear()
                return
            self.sequence += 1
            stamp = now()
            turn = ActiveTurn(TurnSnapshot(
                id=uuid4(), session_id=self.context.session_id, sequence=self.allocate() if self.allocate else self.sequence, revision=1,
                state="CAPTURING", started_at=stamp - timedelta(seconds=len(self.preroll) / PCM_BYTES_PER_SECOND),
                language=self.context.language, stt_provider=self.speech.name,
            ))
            self.active = turn
            self.turns[self.sequence] = turn
            self._snapshot(turn)
            self._event(turn, "turn.started", state="CAPTURING")
            self._append(turn, bytes(self.preroll))
            self.preroll.clear()
            turn.recognition_task = self.spawn(self._recognize(turn))
            turn.limit_task = self.spawn(self._limit(turn))
            return
        turn = self.active
        self._append(turn, pcm)
        if self.active is turn and not speaking:
            self._close_capture(turn, "SILENCE")

    def _append(self, turn, pcm):
        remaining = int(self.max_seconds * PCM_BYTES_PER_SECOND) + PRE_ROLL_BYTES - len(turn.pcm)
        data = pcm[:max(0, remaining)]
        turn.pcm.extend(data)
        try:
            turn.chunks.put_nowait(data)
        except asyncio.QueueFull:
            self._fail(turn, "STT_BACKPRESSURE")
            return
        if len(turn.pcm) >= int(self.max_seconds * PCM_BYTES_PER_SECOND) + PRE_ROLL_BYTES:
            self._close_capture(turn, "MAX_DURATION")

    async def _limit(self, turn):
        await asyncio.sleep(self.max_seconds)
        if self.active is turn:
            self._close_capture(turn, "MAX_DURATION")

    def _close_capture(self, turn, reason):
        if turn.snapshot.state != "CAPTURING":
            return
        self.active = None
        self.preroll.clear()
        if reason != "SILENCE":
            self.rearm = True
        if turn.limit_task and turn.limit_task is not asyncio.current_task():
            turn.limit_task.cancel()
        turn.closed_at = monotonic()
        s = turn.snapshot
        s.ended_at, s.end_reason = now(), reason
        s.audio_duration_ms = len(turn.pcm) * 1000 // PCM_BYTES_PER_SECOND
        s.state = "WAITING_FOR_FINAL_TRANSCRIPT"
        # A bounded queue may be full only on a failed STT path, where no flush is needed.
        if not turn.chunks.full():
            turn.chunks.put_nowait(None)
        self._snapshot(turn)
        self._start_upload(turn)
        turn.final_deadline = self.spawn(self._deadline(turn))
        if reason == "MAX_DURATION":
            self._event(turn, "turn.limit", code="MAX_DURATION", state=s.state)

    async def _deadline(self, turn):
        await asyncio.sleep(self.final_timeout)
        if turn.snapshot.state not in TURN_TERMINAL:
            self._fail(turn, "STT_TIMEOUT")

    def _result(self, turn, result):
        if (turn.snapshot.state in TURN_TERMINAL or result.turn_id != turn.snapshot.id
                or result.generation != turn.generation):
            return
        if result.final:
            if result.result_id in turn.results:
                return
            turn.results[result.result_id] = result
            turn.partial = ""
        else:
            # Azure can repeat the last partial after committing that same result.
            if result.result_id in turn.results:
                return
            turn.partial = result.text
        text = self._text(turn, partial=True)
        if len(text) > 16000:
            self._fail(turn, "TRANSCRIPT_TOO_LARGE")
            return
        if monotonic() - turn.last_partial_at >= 0.1:
            turn.last_partial_at = monotonic()
            self._event(turn, "transcript.partial", text=text)

    def _text(self, turn, partial=False):
        segments = sorted(turn.results.values(), key=lambda item: (item.offset_ms, item.result_id))
        return " ".join([r.text.strip() for r in segments] + ([turn.partial.strip()] if partial else [])).strip()

    async def _recognize(self, turn):
        try:
            turn.recognizer = self.speech.create(
                turn.snapshot.id, turn.generation, self.context.language,
                lambda result: self._result(turn, result),
            )
            await asyncio.wait_for(turn.recognizer.start(), 5)
            while True:
                pcm = await turn.chunks.get()
                if pcm is None:
                    break
                await asyncio.wait_for(turn.recognizer.write_audio(pcm), 2)
            await turn.recognizer.finish_input()
            if turn.snapshot.state in TURN_TERMINAL:
                return
            turn.snapshot.transcript = self._text(turn)
            turn.snapshot.state = "FINALIZED"
            if not turn.snapshot.transcript:
                turn.snapshot.error_code = "EMPTY_TRANSCRIPT"
            segments = list(turn.results.values())
            duration = sum(r.duration_ms for r in segments)
            if segments and duration and all(r.confidence is not None for r in segments):
                turn.snapshot.stt_confidence = sum(r.confidence * r.duration_ms for r in segments) / duration
            self._snapshot(turn)
            self._event(turn, "transcript.final", text=turn.snapshot.transcript,
                        state="FINALIZED", code=turn.snapshot.error_code,
                        retryable=not bool(turn.snapshot.transcript))
            self.metric("endpoint_to_final_ms", round((monotonic() - turn.closed_at) * 1000))
            self.spawn(self._deliver())
        except asyncio.CancelledError:
            raise
        except SpeechError as error:
            self._fail(turn, error.code)
            if error.fatal:
                self.accepting = False
                self.metric("stt_fatal", 1)
        except TimeoutError:
            self._fail(turn, "STT_TIMEOUT")
        except Exception:
            self._fail(turn, "STT_UNAVAILABLE")
        finally:
            if turn.final_deadline:
                turn.final_deadline.cancel()
            if turn.recognizer:
                await turn.recognizer.cancel()
            while not turn.chunks.empty():
                turn.chunks.get_nowait()
            turn.results.clear()
            turn.partial = ""

    def _fail(self, turn, code, *, cancelled=False):
        if turn.snapshot.state in TURN_TERMINAL:
            return
        if turn.snapshot.state == "CAPTURING":
            self._close_capture(turn, code)
        turn.snapshot.state = "CANCELLED" if cancelled else "FAILED"
        turn.snapshot.error_code = code
        self._snapshot(turn)
        self._event(turn, "turn.failed", code=code, retryable=not cancelled and code != "STT_CONFIGURATION")
        self.metric("stt_failures", 1)
        if turn.recognition_task and turn.recognition_task is not asyncio.current_task():
            turn.recognition_task.cancel()
        self.spawn(self._deliver())

    async def _deliver(self):
        async with self.delivery_lock:
            while self.next_delivery in self.turns:
                turn = self.turns[self.next_delivery]
                s = turn.snapshot
                if s.state not in TURN_TERMINAL:
                    break
                self.next_delivery += 1
                if not self.stopped and s.state == "FINALIZED" and s.transcript and not turn.delivered:
                    turn.delivered = True
                    try:
                        await self.sink.consume(FinalizedUserTurn(
                            s.id, s.session_id, s.sequence, s.transcript, s.language,
                            s.started_at, s.ended_at, self.context,
                        ))
                    except Exception:
                        self.metric("handoff_failures", 1)

    def _start_upload(self, turn):
        size = len(turn.pcm)
        if len(self.audio_tasks) >= 4 or self.audio_bytes + size > 8 * 1024 * 1024:
            turn.pcm.clear()
            turn.snapshot.audio_status = "FAILED"
            self._snapshot(turn)
            self.metric("recordings_dropped", 1)
            self._event(turn, "turn.persistence", audio_status="FAILED", transcript_status="PENDING")
            return
        # Transfer ownership: the capture buffer is never mutated after endpointing.
        pcm, turn.pcm = turn.pcm, bytearray()
        self.audio_bytes += size
        task = self.spawn(self._upload(turn, pcm))
        self.audio_tasks.add(task)
        task.add_done_callback(self.audio_tasks.discard)
        self.metric("audio_queue_depth", len(self.audio_tasks))

    async def _upload(self, turn, pcm):
        began = monotonic()
        s = turn.snapshot
        key = f"voice/{self.context.user_id}/{s.session_id}/user/{s.id}.opus"
        succeeded = False
        try:
            audio = await self.encoder(bytes(pcm))
            delay = 0.5
            async with asyncio.timeout(self.retry_seconds):
                while True:
                    try:
                        await self.storage.upload(key, audio)
                        succeeded = True
                        break
                    except StorageError as error:
                        if not error.retryable:
                            raise
                        self.metric("audio_upload_retries", 1)
                        await asyncio.sleep(delay)
                        delay = min(delay * 2, 4)
        except (Exception, asyncio.CancelledError):
            self.metric("audio_upload_failures", 1)
        finally:
            self.audio_bytes -= len(pcm)
            pcm.clear()
            s.audio_status = "UPLOADED" if succeeded else "FAILED"
            if succeeded:
                s.audio_storage_key, s.audio_storage_provider = key, self.storage.name
                s.audio_storage_bucket = self.storage.bucket
            self._snapshot(turn)
            self._event(turn, "turn.persistence", audio_status=s.audio_status,
                        transcript_status="PENDING" if s.id in self.pending else "SAVED")
            self.metric("audio_upload_ms", round((monotonic() - began) * 1000))

    def disconnect(self):
        for turn in list(self.turns.values()):
            if turn.snapshot.state not in TURN_TERMINAL:
                self._fail(turn, "USER_DISCONNECTED", cancelled=True)
        self.preroll.clear()
        self.rearm = True

    async def close(self):
        self.stopped = True
        self.accepting = False
        for turn in list(self.turns.values()):
            if turn.snapshot.state not in TURN_TERMINAL:
                self._fail(turn, "SESSION_ENDED", cancelled=True)
        try:
            async with asyncio.timeout(10):
                if self.tasks:
                    await asyncio.gather(*list(self.tasks), return_exceptions=True)
                while self.pending:
                    await asyncio.sleep(0.05)
        except TimeoutError:
            pass
        for task in list(self.tasks):
            task.cancel()
        if self.tasks:
            await asyncio.gather(*list(self.tasks), return_exceptions=True)
        self.preroll.clear()
