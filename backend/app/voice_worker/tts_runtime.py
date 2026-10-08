"""One interruptible assistant response, independently persisted and recorded."""
import asyncio
from dataclasses import dataclass, field
from time import monotonic
from uuid import UUID, uuid4

from app.db.base import now
from app.integrations.audio_storage import StorageError
from app.integrations.tts import TTSError
from app.modules.voice.turns import TurnSnapshot
from app.voice_worker.encoding import encode_opus


@dataclass
class Playback:
    snapshot: TurnSnapshot
    pcm: bytearray = field(default_factory=bytearray)
    task: object = None
    cancelled: bool = False
    began: bool = False
    reason: str = 'BARGE_IN'


class TTSRuntime:
    def __init__(self, context, config, provider, storage, allocate, emit, persist, output, flush, metric):
        self.context, self.config, self.provider, self.storage = context, config, provider, storage
        self.allocate, self.emit, self.persist = allocate, emit, persist
        self.output, self.flush, self.metric = output, flush, metric
        self.active = None
        self.seen = set()
        self.turns = {}
        self.tasks = set()
        self.uploads = set()
        self.pending = {}
        self.minimum_generation = 0
        self.latest_speech = 0
        self.present = False
        self.closed = False
        self.flush_task = None

    def spawn(self, coro):
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        def finished(task):
            self.tasks.discard(task)
            if not task.cancelled() and task.exception():
                self.metric('tts_background_failures', 1)
        task.add_done_callback(finished)
        return task

    def snapshot(self, turn):
        turn.snapshot.revision += 1
        self.pending[turn.snapshot.id] = turn.snapshot.revision
        self.persist(turn.snapshot.model_dump(mode='json'))

    def event(self, turn, kind):
        s = turn.snapshot
        self.emit(kind, session_id=s.session_id, turn_id=s.id, response_id=str(s.response_id),
                  sequence=s.sequence, revision=s.revision, generation=s.generation,
                  state=s.state, code=s.error_code, audio_status=s.audio_status)

    def acknowledge(self, turn_id, revision, success):
        key = UUID(str(turn_id))
        if key not in self.turns:
            return False
        if self.pending.get(key, revision + 1) <= revision:
            self.pending.pop(key, None)
        turn = self.turns[key]
        self.emit('turn.persistence', session_id=self.context.session_id, turn_id=key,
                  sequence=turn.snapshot.sequence, revision=turn.snapshot.revision,
                  transcript_status='SAVED' if success else 'FAILED', snapshot_revision=revision,
                  audio_status=turn.snapshot.audio_status)
        return True

    def interrupt(self, reason='BARGE_IN', *, sequence=None, generation=None):
        if sequence is not None:
            self.latest_speech = max(self.latest_speech, sequence)
        if generation is not None:
            self.minimum_generation = max(self.minimum_generation, generation)
        turn = self.active
        if turn and not turn.cancelled:
            turn.cancelled, turn.reason = True, reason
            turn.snapshot.ended_at = now()
            turn.task.cancel()
            if not turn.began:
                turn.snapshot.state, turn.snapshot.end_reason = 'CANCELLED', reason
                turn.snapshot.ended_at, turn.snapshot.audio_status = now(), 'SKIPPED'
                self.snapshot(turn)
                self.event(turn, 'assistant.interrupted')
                self.active = None
            # Flush starts locally; never wait for provider stop or persistence.
            async def flush_output():
                began = monotonic()
                try:
                    await self.flush()
                finally:
                    self.metric('tts_interrupt_ms', round((monotonic() - began) * 1000))
            self.flush_task = self.spawn(flush_output())

    def offer(self, response, *, speech_sequence, error=None):
        if (self.closed or not self.present or response['id'] in self.seen
                or speech_sequence < self.latest_speech or response['generation'] < self.minimum_generation):
            return
        self.interrupt('SUPERSEDED')
        self.minimum_generation = response['generation']
        self.seen.add(response['id'])
        style, rate = self.config.expression(self.context.language, response['code'])
        s = TurnSnapshot(id=uuid4(), session_id=self.context.session_id, sequence=self.allocate(), revision=1,
            speaker='ASSISTANT', state='SYNTHESIZING', started_at=now(), transcript=response['text'],
            language=self.context.language, response_id=response['id'], generation=response['generation'],
            tts_provider=self.provider.name, tts_voice=self.config.voice(self.context.language),
            tts_style=style, tts_rate=rate)
        turn = Playback(s)
        self.turns[s.id] = turn
        self.active = turn
        self.snapshot(turn)
        turn.task = self.spawn(self.run(turn, response['code'], error, self.flush_task))

    def current(self, turn):
        return self.active is turn and not turn.cancelled and not self.closed and self.present

    async def run(self, turn, code, error, flush_task):
        turn.began = True
        began = monotonic()
        s = turn.snapshot
        try:
            if flush_task:
                await asyncio.shield(flush_task)
            if error:
                raise TTSError(error)
            if len(self.pending) > 64:
                raise TTSError('TTS_PERSISTENCE_BUSY')
            source = self.provider.stream(s.transcript, s.language, code)
            buffer = bytearray()
            async def send_chunk(data):
                if not self.current(turn):
                    raise asyncio.CancelledError()
                if len(turn.pcm) + len(data) > 60 * 48000:
                    raise TTSError('TTS_MAX_DURATION')
                await asyncio.wait_for(self.output(turn, data), 2)
                if s.state == 'SYNTHESIZING' and turn.pcm:
                    s.state = 'SPEAKING'
                    self.snapshot(turn)
                    self.event(turn, 'assistant.started')
                    self.metric('tts_first_audio_ms', round((monotonic() - began) * 1000))
            try:
                async for chunk in source:
                    if not chunk or len(chunk) % 2:
                        raise TTSError('TTS_INVALID_AUDIO')
                    buffer.extend(chunk)
                    while len(buffer) >= 960:
                        data = bytes(buffer[:960])
                        del buffer[:960]
                        await send_chunk(data)
                if buffer:
                    await send_chunk(bytes(buffer).ljust(960, b'\0'))
            finally:
                await source.aclose()
            if not turn.pcm:
                raise TTSError('TTS_EMPTY_AUDIO')
            await asyncio.wait_for(self.output(turn, b''), 2)
            s.state, s.end_reason = 'FINALIZED', 'COMPLETED'
        except asyncio.CancelledError:
            s.state, s.end_reason = 'CANCELLED', turn.reason
        except Exception as exc:
            s.state, s.error_code = 'FAILED', exc.code if isinstance(exc, TTSError) else 'TTS_UNAVAILABLE'
            s.end_reason = s.error_code
            if self.active is turn:
                await self.flush()
        finally:
            if self.active is turn:
                self.active = None
            s.ended_at = s.ended_at or now()
            s.audio_duration_ms = len(turn.pcm) * 1000 // 48000
            if not turn.pcm:
                s.audio_status = 'SKIPPED'
            self.snapshot(turn)
            self.metric('tts_' + s.state.lower(), 1)
            self.event(turn, {'FINALIZED': 'assistant.completed', 'CANCELLED': 'assistant.interrupted',
                              'FAILED': 'assistant.failed'}[s.state])
            if turn.pcm:
                if len(self.uploads) >= 4 or sum(len(t.pcm) for t in self.turns.values()) > 8 * 1024 * 1024:
                    turn.pcm.clear()
                    s.audio_status = 'FAILED'
                    self.snapshot(turn)
                else:
                    task = self.spawn(self.upload(turn))
                    self.uploads.add(task)
                    task.add_done_callback(self.uploads.discard)

    async def upload(self, turn):
        s = turn.snapshot
        key = f'voice/{self.context.user_id}/{s.session_id}/assistant/{s.id}.opus'
        try:
            audio = await encode_opus(bytes(turn.pcm), sample_rate=24000)
            turn.pcm.clear()
            async with asyncio.timeout(30):
                delay = 0.5
                while True:
                    try:
                        await self.storage.upload(key, audio)
                        break
                    except StorageError as exc:
                        if not exc.retryable:
                            raise
                        await asyncio.sleep(delay)
                        delay = min(4, delay * 2)
            s.audio_status = 'UPLOADED'
            s.audio_storage_key, s.audio_storage_provider, s.audio_storage_bucket = key, self.storage.name, self.storage.bucket
        except (Exception, asyncio.CancelledError):
            s.audio_status = 'FAILED'
        finally:
            turn.pcm.clear()
            self.snapshot(turn)
            self.emit('turn.persistence', session_id=s.session_id, turn_id=s.id, sequence=s.sequence,
                      revision=s.revision, audio_status=s.audio_status, transcript_status='PENDING')

    async def close(self):
        if self.closed:
            return
        self.closed = True
        self.interrupt('SESSION_ENDED')
        try:
            async with asyncio.timeout(8):
                while self.tasks or self.pending:
                    await asyncio.sleep(0.05)
        except TimeoutError:
            pass
        for task in list(self.tasks):
            task.cancel()
        await asyncio.gather(*list(self.tasks), return_exceptions=True)
