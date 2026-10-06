import asyncio
from dataclasses import FrozenInstanceError
from uuid import uuid4

import pytest

from app.db.base import now
from app.voice_worker.bot import SessionContext, tone
from app.voice_worker.process import BotProcess


def context():
    return {
        "session_id": str(uuid4()),
        "user_id": str(uuid4()),
        "language": "hi",
        "location": {
            "latitude": 17.4,
            "longitude": 78.4,
            "accuracy_m": 10,
            "captured_at": now().isoformat(),
        },
    }


def test_immutable_context_and_audio_fixture():
    data = context()
    parsed = SessionContext.parse(data)
    assert parsed.latitude == data["location"]["latitude"]
    assert parsed.language == "hi"
    with pytest.raises(FrozenInstanceError):
        parsed.latitude = 0
    assert len(tone()) == 12000


def test_process_failure_uses_sanitized_ipc_and_stops():
    pytest.importorskip("pipecat")

    async def run():
        bot = await BotProcess.start({"token": "must-never-be-emitted", "context": {}})
        try:
            assert await asyncio.wait_for(bot.event(), 20) == "failed"
            assert "must-never-be-emitted" not in str(bot.failure)
            assert bot.failure["error_type"] == "KeyError"
        finally:
            await bot.stop()
        assert bot.process.returncode is not None

    asyncio.run(run())


def test_pipeline_uses_context_and_recognizes_existing_participant(monkeypatch):
    pytest.importorskip("pipecat")
    from pipecat.pipeline.worker import PipelineWorker
    from pipecat.processors.frame_processor import FrameProcessor
    from pipecat.transports.daily import transport as daily_module
    from pipecat.workers.runner import WorkerRunner

    from app.voice_worker.bot import run_bot

    data = context()
    user_id = "user-" + data["session_id"].replace("-", "")
    events, transports = [], []

    class FakeTransport:
        def __init__(self, url, token, name, params):
            assert params.audio_in_enabled and params.audio_out_enabled
            assert not params.transcription_enabled and not params.camera_out_enabled
            self.handlers = {}
            transports.append(self)

        def input(self):
            return FrameProcessor()

        def output(self):
            return FrameProcessor()

        def event_handler(self, name):
            def decorate(function):
                self.handlers[name] = function
                return function

            return decorate

        def participants(self):
            return {"remote": {"id": "participant", "info": {"userId": user_id}}}

    async def fake_run(self, worker):
        assert isinstance(worker, PipelineWorker)
        transport = transports[0]
        await transport.handlers["on_joined"](transport, {})
        participant = transport.participants()["remote"]
        await transport.handlers["on_participant_joined"](transport, participant)
        await transport.handlers["on_participant_left"](transport, participant, "left")

    monkeypatch.setattr(daily_module, "DailyTransport", FakeTransport)
    monkeypatch.setattr(WorkerRunner, "run", fake_run)

    async def run():
        reader = asyncio.StreamReader()

        await run_bot(
            {"context": data, "room_url": "fixture", "token": "fixture"},
            reader,
            lambda kind, **fields: events.append(kind),
        )

    asyncio.run(run())
    assert events == ["ready", "user_joined", "user_left"]
