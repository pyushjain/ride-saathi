import asyncio
import json
import shutil
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.integrations.audio_storage import StorageError
from app.integrations.audio_storage.r2 import R2AudioStore
from app.integrations.speech.azure import AzureRecognition
from app.voice_worker.bot import tone
from app.voice_worker.encoding import encode_opus
from app.voice_worker.stt_config import STTConfig


def test_azure_normalizes_ticks_confidence_and_drops_callbacks_after_close():
    import azure.cognitiveservices.speech as sdk

    async def run():
        results = []
        recognizer = AzureRecognition("secret", "region", uuid4(), uuid4(), "hi", results.append)
        result = SimpleNamespace(reason=sdk.ResultReason.RecognizedSpeech, text="home",
                                 result_id="phrase-1", offset=5_000_000, duration=10_000_000,
                                 json=json.dumps({"NBest": [{"Confidence": 0.9}]}))
        recognizer._result(SimpleNamespace(result=result), True)
        await asyncio.sleep(0)
        assert results[0].offset_ms == 500 and results[0].duration_ms == 1000
        assert results[0].confidence == 0.9
        await recognizer.cancel()
        recognizer._result(SimpleNamespace(result=result), True)
        await asyncio.sleep(0)
        assert len(results) == 1
    asyncio.run(run())


def test_azure_eos_is_success_and_auth_failure_is_sanitized():
    import azure.cognitiveservices.speech as sdk

    async def run():
        for reason, code, fatal in [
            (sdk.CancellationReason.EndOfStream, sdk.CancellationErrorCode.NoError, False),
            (sdk.CancellationReason.Error, sdk.CancellationErrorCode.AuthenticationFailure, True),
        ]:
            recognizer = AzureRecognition("secret", "region", uuid4(), uuid4(), "en", lambda _: None)
            recognizer._cancelled(SimpleNamespace(result=SimpleNamespace(cancellation_details=SimpleNamespace(
                reason=reason, error_code=code, error_details="secret provider details",
            ))))
            await asyncio.sleep(0)
            assert recognizer.done.done()
            if fatal:
                assert recognizer.failure.fatal
                assert str(recognizer.failure) == "STT_CONFIGURATION"
            else:
                assert recognizer.failure is None
    asyncio.run(run())


def test_r2_uses_private_upload_and_stable_key():
    calls = []

    class Client:
        def put_object(self, **kwargs):
            calls.append(kwargs)

        def delete_object(self, **kwargs):
            calls.append(kwargs)

    async def run():
        store = R2AudioStore("https://fixture.example", "private", "key", "secret", client=Client())
        await store.upload("turn.opus", b"audio")
        await store.delete("turn.opus")

    asyncio.run(run())
    assert calls[0] == dict(Bucket="private", Key="turn.opus", Body=b"audio", ContentType="audio/ogg")
    assert calls[1] == dict(Bucket="private", Key="turn.opus")


def test_storage_errors_are_sanitized_and_not_all_retryable():
    class Failure(Exception):
        response = {"ResponseMetadata": {"HTTPStatusCode": 403}}

    class Client:
        def put_object(self, **kwargs):
            raise Failure("secret raw response")

    async def run():
        store = R2AudioStore("https://fixture.example", "private", "key", "secret", client=Client())
        with pytest.raises(StorageError) as caught:
            await store.upload("turn.opus", b"audio")
        assert not caught.value.retryable
        assert "secret" not in str(caught.value)
    asyncio.run(run())


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg required")
def test_opus_is_decodable_mono_and_correct_duration():
    async def run():
        pcm = tone()  # 6000 samples; interpreted here as 375 ms at the capture rate.
        encoded = await encode_opus(pcm)
        decoder = await asyncio.create_subprocess_exec(
            "ffmpeg", "-v", "error", "-i", "pipe:0", "-f", "s16le", "-ar", "16000", "-ac", "1", "pipe:1",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        )
        decoded, _ = await decoder.communicate(encoded)
        assert decoder.returncode == 0 and len(decoded) == len(pcm)
        assert any(decoded)
    asyncio.run(run())


def test_enabled_configuration_requires_all_credentials():
    with pytest.raises(ValueError):
        STTConfig("", "", "", "", "", "").validate()
    with pytest.raises(ValueError):
        STTConfig("key", "region", "http://unsafe", "bucket", "key", "secret").validate()
    STTConfig("key", "region", "https://fixture.example", "bucket", "key", "secret").validate()


def test_silero_endpoint_waits_for_configured_silence(monkeypatch):
    from pipecat.audio.vad.silero import SileroVADAnalyzer
    from pipecat.audio.vad.vad_analyzer import VADParams, VADState

    async def run():
        vad = SileroVADAnalyzer(sample_rate=16000, params=VADParams(start_secs=0.2, stop_secs=0.7))
        vad.set_sample_rate(16000)
        # Keep the actual analyzer timing; only replace neural confidence and volume.
        monkeypatch.setattr(vad, "voice_confidence", lambda audio: 1.0 if any(audio) else 0.0)
        monkeypatch.setattr(vad, "_get_smoothed_volume", lambda audio: 1.0)
        try:
            for _ in range(10):
                state = await vad.analyze_audio(b"\x01\x00" * 512)
            assert state == VADState.SPEAKING
            for _ in range(20):  # 640 ms: still inside this turn.
                state = await vad.analyze_audio(b"\0" * 1024)
            assert state == VADState.STOPPING
            for _ in range(2):  # Quantized to Silero's 32 ms windows: 704 ms.
                state = await vad.analyze_audio(b"\0" * 1024)
            assert state == VADState.QUIET
        finally:
            await vad.cleanup()
    asyncio.run(run())


@pytest.mark.parametrize("agent_enabled", [False, True])
def test_runtime_consumes_pcm_and_targets_only_verified_participant(monkeypatch, agent_enabled):
    from pipecat.frames.frames import InputAudioRawFrame

    from app.integrations.audio_storage import r2
    from app.integrations.speech import azure
    from app.voice_worker.bot import SessionContext
    from app.voice_worker.stt_pipeline import STTRuntime
    from tests.test_turn_manager import Speech, Storage
    from tests.test_voice_bot import context

    async def run():
        sent, agent_events = [], []
        provider, store = Speech(), Storage()
        store.close = lambda: None
        monkeypatch.setattr(azure, "AzureSpeechProvider", lambda *args: provider)
        monkeypatch.setattr(r2, "R2AudioStore", lambda *args: store)

        class Output:
            async def send_message(self, frame):
                sent.append(frame)

        class Transport:
            def output(self):
                return Output()

        runtime = None

        def emit(kind, **fields):
            if kind.startswith("agent_"):
                agent_events.append((kind, fields))
            if kind == "turn_snapshot":
                snapshot = fields["snapshot"]
                asyncio.get_running_loop().call_soon(
                    runtime.manager.acknowledge, snapshot["id"], snapshot["revision"], True
                )

        runtime = STTRuntime(SessionContext.parse(context()), dict(
            azure_key="key", azure_region="region", r2_endpoint="https://fixture.example",
            r2_bucket="private", r2_access_key="key", r2_secret_key="secret",
        ), Transport(), emit, agent_enabled=agent_enabled)
        from pipecat.audio.vad.vad_analyzer import VADState

        states = iter([VADState.SPEAKING, VADState.QUIET])

        async def analyze(audio):
            return next(states)

        monkeypatch.setattr(runtime.vad, "analyze_audio", analyze)
        frame = InputAudioRawFrame(audio=b"\0" * 640, sample_rate=16000, num_channels=1)
        await runtime.audio(frame)
        assert runtime.manager.sequence == 0
        runtime.participants.add("verified-participant")
        await runtime.audio(frame)
        await asyncio.sleep(0.01)
        await runtime.audio(frame)
        await asyncio.sleep(0.05)
        await runtime.close()
        assert provider.instances[0].audio == b"\0" * 1280
        assert sent and all(frame.participant_id == "verified-participant" for frame in sent)
        assert any(frame.message["type"] == "transcript.final" for frame in sent)
        if agent_enabled:
            assert [kind for kind, _ in agent_events] == ["agent_started", "agent_final"]
            assert agent_events[0][1]["turn_id"] == agent_events[1][1]["turn_id"]
            assert agent_events[1][1]["transcript"]
        else:
            assert not agent_events
    asyncio.run(run())
