"""Assistant output is bounded, cancellable and tied to a committed response."""
import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.db.models.voice_turn import VoiceTurnRow
from app.integrations.tts import TTSError
from app.integrations.tts.azure import ssml
from app.modules.agent import repository as repo
from app.modules.voice import turns
from app.modules.voice.tts import admit
from app.voice_worker.tts_config import TTSConfig
from app.voice_worker.tts_runtime import TTSRuntime
from tests.test_agent import prepared
from tests.test_agent import voice as agent_voice


@pytest.fixture
def voice(client, factory):
    return agent_voice.__wrapped__(client, factory)


def test_ssml_is_escaped_and_uses_default_delivery():
    config = TTSConfig('key', 'region')
    config.validate()
    value = ssml(config, '<voice> & hospital', 'en', 'HANDOFF_READY')
    assert '&lt;voice&gt; &amp; hospital' in value
    for language in ('en', 'hi', 'te'):
        for code in ('HANDOFF_READY', 'CONFIRM_PLACE', 'PROVIDER_UNAVAILABLE', 'NO_PLACES', 'PLEASE_REPEAT'):
            value = ssml(config, 'test', language, code)
            assert 'express-as' not in value
            assert 'prosody' not in value
            assert config.expression(language, code) == (None, 0)


def test_assistant_persistence_and_limits(voice, factory):
    row, claim = prepared(voice, factory)
    response = repo.pending_delivery(factory, *claim)
    settings = Settings(tts_rate_limit_per_minute=1, tts_global_rate_limit_per_minute=2)
    assert admit(factory, *claim, response, settings) is None
    assert admit(factory, *claim, response, settings) == 'TTS_RATE_LIMITED'
    snapshot = turns.TurnSnapshot(id=uuid4(), session_id=row.id, sequence=2, revision=1,
        speaker='ASSISTANT', state='SYNTHESIZING', started_at=row.created_at,
        language=row.language, response_id=response['id'], generation=response['generation'],
        transcript=response['text'], tts_provider='azure', tts_voice='te-IN-ShrutiNeural')
    turns.save(factory, *claim, snapshot)
    snapshot.state, snapshot.end_reason, snapshot.ended_at = 'CANCELLED', 'BARGE_IN', row.created_at
    snapshot.audio_status, snapshot.revision = 'SKIPPED', 2
    turns.save(factory, *claim, snapshot)
    with factory() as db:
        saved = db.scalar(select(VoiceTurnRow).where(VoiceTurnRow.response_id == snapshot.response_id))
        assert saved.state == 'CANCELLED' and saved.transcript == response['text']
    snapshot.transcript = 'forged'
    with pytest.raises(ValueError):
        turns.save(factory, *claim, snapshot)


def harness(provider):
    ctx = SimpleNamespace(session_id=uuid4(), user_id=uuid4(), language='en')
    snapshots, events, output = [], [], []
    count = 0
    def allocate():
        nonlocal count
        count += 1
        return count
    async def send(turn, pcm):
        if not pcm:
            return
        await asyncio.sleep(0)
        turn.pcm.extend(pcm)
        output.append(pcm)
    async def flush():
        pass
    runtime = TTSRuntime(ctx, TTSConfig('key', 'region'), provider, None, allocate,
        lambda kind, **kw: events.append((kind, kw)), snapshots.append, send, flush, lambda *a: None)
    runtime.present = True
    # Storage behavior is covered independently; avoid FFmpeg in lifecycle tests.
    async def upload(turn):
        turn.pcm.clear()
        turn.snapshot.audio_status = 'UPLOADED'
    runtime.upload = upload
    response = dict(id=str(uuid4()), generation=1, text='Where would you like to go?', code='ASK_DESTINATION')
    return runtime, response, snapshots, events, output


def test_stream_output_deduplication_and_stale_fence():
    class Provider:
        name = 'fake'
        async def stream(self, *args):
            yield b'\x01\x00' * 601
    async def run():
        runtime, response, snapshots, events, output = harness(Provider())
        runtime.offer(response, speech_sequence=1)
        await runtime.active.task
        assert len(output) == 2 and len(b''.join(output)) == 1920
        assert snapshots[-1]['state'] == 'FINALIZED'
        assert [e[0] for e in events] == ['assistant.started', 'assistant.completed']
        runtime.offer(response, speech_sequence=1)
        assert len(runtime.turns) == 1
        runtime.interrupt(sequence=3)
        runtime.offer({**response, 'id': str(uuid4()), 'generation': 2}, speech_sequence=2)
        assert len(runtime.turns) == 1
        await asyncio.gather(*runtime.tasks)
    asyncio.run(run())


def test_barge_in_cancels_provider_and_keeps_partial_audio():
    cancelled = []
    class Provider:
        name = 'fake'
        async def stream(self, *args):
            try:
                yield b'\x01\x00' * 480
                await asyncio.sleep(30)
            finally:
                cancelled.append(True)
    async def run():
        runtime, response, snapshots, events, output = harness(Provider())
        runtime.offer(response, speech_sequence=1)
        task = runtime.active.task
        while not output:
            await asyncio.sleep(0)
        runtime.interrupt(sequence=2)
        await task
        await asyncio.gather(*runtime.tasks)
        assert cancelled and len(output) == 1
        assert snapshots[-1]['state'] == 'CANCELLED'
        assert snapshots[-1]['audio_duration_ms'] == 20
        assert events[-1][0] == 'assistant.interrupted'
    asyncio.run(run())


def test_failed_synthesis_keeps_text_and_skips_empty_recording():
    class Provider:
        name = 'fake'
        async def stream(self, *args):
            raise TTSError('TTS_TIMEOUT')
            yield b''
    async def run():
        runtime, response, snapshots, events, output = harness(Provider())
        runtime.offer(response, speech_sequence=1)
        await runtime.active.task
        assert snapshots[-1]['audio_status'] == 'SKIPPED'
        assert snapshots[-1]['transcript'] == response['text']
        assert events[-1][1]['code'] == 'TTS_TIMEOUT' and not output
    asyncio.run(run())


def test_cancel_before_synthesis_task_starts():
    class Provider:
        name = 'fake'
        async def stream(self, *args):
            raise AssertionError('Cancelled response must not reach the provider')
            yield b''
    async def run():
        runtime, response, snapshots, events, output = harness(Provider())
        runtime.offer(response, speech_sequence=1)
        runtime.interrupt(sequence=2)
        await asyncio.gather(*runtime.tasks, return_exceptions=True)
        assert snapshots[-1]['state'] == 'CANCELLED'
        assert snapshots[-1]['audio_status'] == 'SKIPPED'
        assert not output
    asyncio.run(run())


def test_admission_failure_does_not_call_provider():
    class Provider:
        name = 'fake'
        async def stream(self, *args):
            raise AssertionError('Rate-limited response must not reach the provider')
            yield b''
    async def run():
        runtime, response, snapshots, events, output = harness(Provider())
        runtime.offer(response, speech_sequence=1, error='TTS_RATE_LIMITED')
        await runtime.active.task
        assert snapshots[-1]['error_code'] == 'TTS_RATE_LIMITED'
        assert snapshots[-1]['audio_status'] == 'SKIPPED'
    asyncio.run(run())


def test_recording_uses_assistant_key_and_storage_failure_is_independent(monkeypatch):
    from app.integrations.audio_storage import StorageError
    from app.voice_worker import tts_runtime
    async def encode(pcm, sample_rate):
        assert sample_rate == 24000 and pcm
        return b'OggSfixture'
    monkeypatch.setattr(tts_runtime, 'encode_opus', encode)
    class Provider:
        name = 'fake'
        async def stream(self, *args):
            yield b'\x01\x00' * 480
    class Storage:
        name, bucket = 'r2', 'test'
        async def upload(self, key, data):
            assert '/assistant/' in key and key.endswith('.opus')
            raise StorageError(retryable=False)
    async def run():
        runtime, response, snapshots, events, output = harness(Provider())
        runtime.storage = Storage()
        runtime.upload = lambda turn: TTSRuntime.upload(runtime, turn)
        runtime.offer(response, speech_sequence=1)
        await runtime.active.task
        await asyncio.gather(*runtime.tasks)
        assert snapshots[-1]['state'] == 'FINALIZED'
        assert snapshots[-1]['audio_status'] == 'FAILED'
        assert snapshots[-1]['audio_storage_key'] is None
    asyncio.run(run())


def test_global_admission_is_atomic_under_concurrent_workers(voice, factory):
    from concurrent.futures import ThreadPoolExecutor
    _, claim = prepared(voice, factory)
    response = repo.pending_delivery(factory, *claim)
    settings = Settings(tts_rate_limit_per_minute=100, tts_global_rate_limit_per_minute=2)
    with ThreadPoolExecutor(max_workers=6) as pool:
        outcomes = list(pool.map(lambda _: admit(factory, *claim, response, settings), range(6)))
    assert outcomes.count(None) == 2
    assert outcomes.count('TTS_RATE_LIMITED') == 4


def test_azure_first_audio_timeout_stops_native_synthesizer(monkeypatch):
    sdk = pytest.importorskip('azure.cognitiveservices.speech')
    from app.integrations.tts.azure import AzureTTS
    stopped = []
    class Signal:
        def connect(self, callback):
            pass
    class Future:
        def get(self):
            return None
    class Synth:
        def __init__(self, **kwargs):
            self.synthesizing = Signal()
            self.synthesis_completed = Signal()
            self.synthesis_canceled = Signal()
        def speak_ssml_async(self, text):
            return Future()
        def stop_speaking_async(self):
            stopped.append(True)
            return Future()
    monkeypatch.setattr(sdk, 'SpeechSynthesizer', Synth)
    async def run():
        provider = AzureTTS(TTSConfig('fixture', 'eastus', timeout=0.02))
        with pytest.raises(TTSError, match='TTS_TIMEOUT'):
            async for _ in provider.stream('Synthetic test', 'en', 'HELP'):
                raise AssertionError('No audio expected')
    asyncio.run(run())
    assert stopped == [True]
