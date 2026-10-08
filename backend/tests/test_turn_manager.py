import asyncio
from dataclasses import replace
from uuid import uuid4

import pytest

from app.integrations.audio_storage import StorageError
from app.integrations.speech import RecognitionEvent, SpeechError
from app.voice_worker.bot import SessionContext
from app.voice_worker.turn_events import messages
from app.voice_worker.turn_manager import FinalTurnSink, TurnManager
from tests.test_voice_bot import context


class Recognizer:
    def __init__(self, turn_id, generation, callback, provider):
        self.id, self.generation, self.callback, self.provider = turn_id, generation, callback, provider
        self.audio = bytearray()
        self.cancelled = False

    async def start(self):
        if self.provider.error:
            raise self.provider.error

    async def write_audio(self, pcm):
        self.audio.extend(pcm)

    def result(self, text, final=True, result_id=None, offset=0):
        frame = RecognitionEvent(self.id, self.generation, result_id or str(uuid4()), text,
                                 final, offset, 500, 0.8)
        self.callback(frame)
        return frame

    async def finish_input(self):
        if self.provider.block:
            await self.provider.block.wait()
        if self.provider.text is not None:
            self.result(self.provider.text)

    async def cancel(self):
        self.cancelled = True


class Speech:
    name = "fake"

    def __init__(self, text="hello", block=None, error=None):
        self.text, self.block, self.error = text, block, error
        self.instances = []

    def create(self, turn_id, generation, language, callback):
        instance = Recognizer(turn_id, generation, callback, self)
        self.instances.append(instance)
        return instance


class Storage:
    name, bucket = "fake", "private"

    def __init__(self, error=None, block=None):
        self.calls, self.error, self.block = [], error, block

    async def upload(self, key, audio):
        self.calls.append((key, audio))
        if self.block:
            await self.block.wait()
        if self.error:
            raise self.error


class Sink(FinalTurnSink):
    def __init__(self):
        self.turns = []

    async def consume(self, turn):
        self.turns.append(turn)


async def encoded(pcm):
    return b"OggS" + pcm


class Harness:
    def __init__(self, speech=None, storage=None, **kwargs):
        self.events, self.snapshots, self.metrics = [], [], []
        self.sink = Sink()
        self.storage = storage or Storage()
        self.speech = speech or Speech()
        self.manager = TurnManager(
            SessionContext.parse(context()), self.speech, self.storage,
            lambda kind, **fields: self.events.append((kind, fields)),
            self.persist, lambda name, value: self.metrics.append((name, value)),
            sink=self.sink, encoder=encoded, **kwargs,
        )

    def persist(self, snapshot):
        self.snapshots.append(snapshot)
        asyncio.get_running_loop().call_soon(
            self.manager.acknowledge, snapshot["id"], snapshot["revision"], True
        )

    async def begin(self):
        self.manager.feed(b"\x01\x00" * 320, True)
        await asyncio.sleep(0.01)
        return self.manager.active

    async def finish(self):
        self.manager.feed(b"\x00\x00" * 320, False)
        await asyncio.sleep(0.03)


def test_turn_handoff_does_not_wait_for_upload_and_context_is_preserved():
    async def run():
        storage = Storage(block=asyncio.Event())
        h = Harness(storage=storage)
        turn = await h.begin()
        await h.finish()
        assert turn.snapshot.state == "FINALIZED"
        assert turn.snapshot.audio_status == "PENDING"
        assert len(h.sink.turns) == 1
        assert h.sink.turns[0].context == h.manager.context
        assert h.sink.turns[0].transcript == "hello"
        storage.block.set()
        await h.manager.close()
        assert turn.snapshot.audio_status == "UPLOADED"
        assert storage.calls[0][0] == (
            f"voice/{h.manager.context.user_id}/{h.manager.context.session_id}/user/{turn.snapshot.id}.opus"
        )
    asyncio.run(run())


def test_phrases_partials_duplicate_and_late_results():
    async def run():
        h = Harness(speech=Speech(text=None))
        turn = await h.begin()
        recognizer = h.speech.instances[0]
        recognizer.result("take", final=False, result_id="a")
        first = recognizer.result("take me", result_id="a")
        recognizer.callback(first)
        recognizer.result("home", result_id="b", offset=500)
        recognizer.result("home", result_id="c", offset=1000)
        recognizer.callback(replace(first, generation=uuid4(), text="wrong"))
        assert turn.snapshot.state == "CAPTURING"
        await h.finish()
        assert h.sink.turns[0].transcript == "take me home home"
        assert turn.snapshot.stt_confidence == pytest.approx(0.8)
        recognizer.result("late")
        assert len(h.sink.turns) == 1
        assert turn.snapshot.transcript == "take me home home"
        await h.manager.close()
    asyncio.run(run())


@pytest.mark.parametrize("mode,expected", [("empty", "EMPTY_TRANSCRIPT"), ("error", "STT_UNAVAILABLE"), ("timeout", "STT_TIMEOUT")])
def test_no_handoff_for_empty_error_or_timeout(mode, expected):
    async def run():
        speech = Speech(text="" if mode == "empty" else "hello",
                        error=SpeechError() if mode == "error" else None,
                        block=asyncio.Event() if mode == "timeout" else None)
        h = Harness(speech=speech, final_timeout=0.02)
        turn = await h.begin()
        if turn is None:
            turn = h.manager.turns[1]
        await h.finish()
        await asyncio.sleep(0.04)
        assert turn.snapshot.error_code == expected
        assert not h.sink.turns
        assert h.storage.calls
        await h.manager.close()
    asyncio.run(run())


def test_max_duration_finalizes_then_requires_silence():
    async def run():
        h = Harness(max_seconds=0.03)
        await h.begin()
        await asyncio.sleep(0.08)
        assert len(h.sink.turns) == 1
        assert h.manager.turns[1].snapshot.end_reason == "MAX_DURATION"
        h.manager.feed(b"\x01\x00" * 320, True)
        assert h.manager.active is None
        h.manager.feed(b"\x00\x00" * 320, False)
        assert await h.begin() is not None
        await h.manager.close()
        assert len(h.sink.turns) == 1
    asyncio.run(run())


def test_new_turn_does_not_receive_previous_delayed_result_and_delivery_is_ordered():
    async def run():
        block = asyncio.Event()
        h = Harness(speech=Speech(text=None, block=block))
        first = await h.begin()
        await h.finish()
        second = await h.begin()
        h.speech.instances[0].result("first")
        h.speech.instances[1].result("second")
        await h.finish()
        assert not h.sink.turns
        block.set()
        await asyncio.sleep(0.03)
        assert [turn.id for turn in h.sink.turns] == [first.snapshot.id, second.snapshot.id]
        assert [turn.transcript for turn in h.sink.turns] == ["first", "second"]
        await h.manager.close()
    asyncio.run(run())


def test_disconnect_cancels_unfinished_turn_and_late_callback_is_ignored():
    async def run():
        h = Harness()
        turn = await h.begin()
        h.manager.disconnect()
        h.speech.instances[0].result("late")
        await asyncio.sleep(0.03)
        assert turn.snapshot.state == "CANCELLED"
        assert not h.sink.turns
        assert turn.snapshot.audio_status == "UPLOADED"
        await h.manager.close()
    asyncio.run(run())


def test_storage_failure_retries_without_repeating_handoff():
    async def run():
        h = Harness(storage=Storage(error=StorageError()), retry_seconds=0.02)
        turn = await h.begin()
        await h.finish()
        await asyncio.sleep(0.03)
        assert len(h.sink.turns) == 1
        assert turn.snapshot.audio_status == "FAILED"
        assert turn.snapshot.audio_storage_key is None
        await h.manager.close()
    asyncio.run(run())


def test_preroll_and_recording_match_stt_audio():
    async def run():
        h = Harness()
        for _ in range(20):
            h.manager.feed(b"\x01\x00" * 320, False)
        turn = await h.begin()
        await h.finish()
        await h.manager.close()
        assert len(h.speech.instances[0].audio) == 9600 + 640
        assert h.storage.calls[0][1][4:] == h.speech.instances[0].audio
        assert turn.snapshot.audio_duration_ms == 320
    asyncio.run(run())


def test_metadata_backpressure_does_not_allocate_an_unbounded_turn():
    async def run():
        h = Harness()
        h.manager.pending = {uuid4(): 1 for _ in range(64)}
        assert await h.begin() is None
        assert h.events[-1][1]["code"] == "PERSISTENCE_UNAVAILABLE"
        h.manager.pending.clear()
        await h.manager.close()
    asyncio.run(run())


def test_utf8_chunking_is_lossless_and_bounded():
    import json

    text = "హైదరాబాద్ हिन्दी \\" * 900
    chunks = messages("transcript.final", session_id=uuid4(), turn_id=uuid4(), text=text)
    assert len(chunks) > 1
    assert "".join(item["text"] for item in chunks) == text
    assert all(len(json.dumps(item, ensure_ascii=False).encode()) < 4096 for item in chunks)
    assert [item["chunk_index"] for item in chunks] == list(range(len(chunks)))


def test_two_draining_turns_apply_backpressure_until_silence():
    async def run():
        block = asyncio.Event()
        h = Harness(speech=Speech(block=block))
        await h.begin()
        await h.finish()
        await h.begin()
        await h.finish()
        assert await h.begin() is None
        assert h.events[-1][1]["code"] == "TURN_BUSY"
        block.set()
        await asyncio.sleep(0.03)
        assert await h.begin() is None  # Still speaking: must pause before retrying.
        h.manager.feed(b"\0" * 640, False)
        assert await h.begin() is not None
        await h.manager.close()
    asyncio.run(run())


def test_audio_queue_exhaustion_drops_only_recording():
    async def run():
        block = asyncio.Event()
        h = Harness(storage=Storage(block=block))
        for _ in range(5):
            await h.begin()
            await h.finish()
        assert len(h.sink.turns) == 5
        assert len(h.manager.audio_tasks) == 4
        assert h.manager.turns[5].snapshot.audio_status == "FAILED"
        assert len(h.manager.pending) == 0
        block.set()
        await h.manager.close()
    asyncio.run(run())


def test_close_does_not_deliver_a_late_final():
    async def run():
        h = Harness(speech=Speech(block=asyncio.Event()))
        await h.begin()
        await h.finish()
        await h.manager.close()
        assert not h.sink.turns
        assert h.manager.turns[1].snapshot.state == "CANCELLED"
        assert not h.manager.tasks and not h.manager.pending
    asyncio.run(run())


def test_daily_event_sender_drains_final_messages_before_close():
    from app.voice_worker.turn_events import ClientEvents

    async def run():
        sent = []

        async def send(message):
            await asyncio.sleep(0.01)
            sent.append(message)

        events = ClientEvents(send, lambda *args: None)
        identity = dict(session_id=uuid4(), turn_id=uuid4(), sequence=1)
        events.emit("transcript.partial", **identity, revision=1, text="old")
        events.emit("transcript.final", **identity, revision=2, text="final")
        await events.close()
        assert len(sent) == 1 and sent[0]["text"] == "final"
    asyncio.run(run())


def test_fatal_stt_failure_disables_capture_and_requests_session_failure():
    async def run():
        h = Harness(speech=Speech(error=SpeechError("STT_CONFIGURATION", fatal=True)))
        await h.begin()
        await asyncio.sleep(0.02)
        assert not h.manager.accepting
        failures = [fields for kind, fields in h.events if kind == "turn.failed"]
        assert failures and not failures[-1]["retryable"]
        assert ("stt_fatal", 1) in h.metrics
        await h.manager.close()
    asyncio.run(run())


def test_assistant_sequence_gaps_do_not_block_user_final_delivery():
    async def run():
        sequences = iter([1, 3])
        h = Harness(allocate=lambda: next(sequences))
        await h.begin()
        await h.finish()
        await h.begin()
        await h.finish()
        assert [turn.sequence for turn in h.sink.turns] == [1, 3]
        await h.manager.close()
    asyncio.run(run())
