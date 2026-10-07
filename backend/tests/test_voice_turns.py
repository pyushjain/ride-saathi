import asyncio
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.db.base import now
from app.db.models.voice_session import VoiceJobRow
from app.db.models.voice_turn import VoiceTurnRow
from app.modules.voice import jobs, turns
from app.voice_worker.persistence import TurnPersistence
from tests.conftest import auth, bootstrap
from tests.test_contract import validate_payload
from tests.test_voice import admitted
from tests.test_voice import voice as setup_voice


@pytest.fixture
def voice(client, factory):
    return setup_voice.__wrapped__(client, factory)


def snapshot(row, **updates):
    stamp = now()
    return turns.TurnSnapshot(
        id=uuid4(), session_id=row.id, sequence=1, revision=1, state="CAPTURING",
        started_at=stamp, language=row.language, stt_provider="azure",
    ).model_copy(update=updates)


def test_turn_history_ownership_and_pagination(voice, factory):
    client, _ = voice
    row = admitted(factory)
    claim = jobs.claim(factory)
    first = snapshot(row)
    turns.save(factory, *claim, first)
    turns.save(factory, *claim, snapshot(row, sequence=2))
    response = client.get(f"/v1/voice/sessions/{row.id}/turns?limit=1", headers=auth())
    assert response.status_code == 200
    data = response.json()
    validate_payload("TurnPage", data)
    assert data["next_after_sequence"] == 1
    assert len(data["turns"]) == 1
    assert not {"audio_storage_key", "audio_storage_bucket", "location"} & data["turns"][0].keys()
    page2 = client.get(f"/v1/voice/sessions/{row.id}/turns?after_sequence=1", headers=auth()).json()
    assert page2["turns"][0]["sequence"] == 2 and page2["next_after_sequence"] is None
    bootstrap(client, "bob")
    assert client.get(f"/v1/voice/sessions/{row.id}/turns", headers=auth("bob")).status_code == 404
    assert client.get(f"/v1/voice/sessions/{row.id}/turns").status_code == 401
    assert client.get(f"/v1/voice/sessions/{row.id}/turns?limit=101", headers=auth()).status_code == 422


def test_newest_snapshot_preserves_both_transcript_and_audio(voice, factory):
    row = admitted(factory)
    claim = jobs.claim(factory)
    start = snapshot(row)
    final = start.model_copy(update=dict(revision=2, state="FINALIZED", ended_at=now(), transcript="home"))
    uploaded = final.model_copy(update=dict(
        revision=3, audio_status="UPLOADED", audio_storage_provider="r2", audio_storage_bucket="private",
        audio_storage_key=f"voice/{row.user_id}/{row.id}/user/{start.id}.opus",
    ))
    # Coalescing can write a full terminal snapshot before the initial insert reaches DB.
    turns.save(factory, *claim, uploaded)
    turns.save(factory, *claim, final)
    turns.save(factory, *claim, start)
    with factory() as db:
        stored = db.get(VoiceTurnRow, start.id)
        assert stored.transcript == "home" and stored.audio_status == "UPLOADED"
        assert stored.revision == 3


def test_lease_takeover_reconciles_unfinished_recordings_and_fences_writes(voice, factory):
    row = admitted(factory)
    claim = jobs.claim(factory)
    jobs.update(factory, *claim, jobs.provisioned("https://fixture.daily.co/room"))
    jobs.update(factory, *claim, jobs.mark_launched)
    data = snapshot(row)
    turns.save(factory, *claim, data)
    with factory.begin() as db:
        db.get(VoiceJobRow, row.id).lease_until = now() - timedelta(seconds=1)
    jobs.claim(factory)
    with pytest.raises(jobs.LeaseLost):
        turns.save(factory, *claim, data)
    with factory() as db:
        stored = db.get(VoiceTurnRow, data.id)
        assert stored.state == "CANCELLED" and stored.audio_status == "FAILED"


def test_audio_key_and_snapshot_session_are_validated(voice, factory):
    row = admitted(factory)
    claim = jobs.claim(factory)
    with pytest.raises(ValueError):
        turns.save(factory, *claim, snapshot(row, session_id=uuid4()))
    with pytest.raises(ValueError):
        turns.save(factory, *claim, snapshot(row, audio_storage_key="foreign.opus"))


def test_metadata_queue_retries_and_acknowledges_only_saved_revision(voice, factory, monkeypatch):
    from app.voice_worker import persistence

    row = admitted(factory)
    claim = jobs.claim(factory)
    original = persistence.save
    calls, acks = [], []

    def flaky(*args):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("temporary")
        return original(*args)

    monkeypatch.setattr(persistence, "save", flaky)

    async def run():
        async def ack(data):
            acks.append(data)

        queue = TurnPersistence(factory, *claim, ack)
        data = snapshot(row)
        queue.submit(data.model_dump(mode="json"))
        await asyncio.sleep(0.1)
        queue.submit(data.model_copy(update=dict(revision=2)).model_dump(mode="json"))
        try:
            async with asyncio.timeout(3):
                while queue.pending:
                    await asyncio.sleep(0.02)
        finally:
            await queue.close()

    asyncio.run(run())
    assert len(calls) >= 2
    assert acks[-1]["success"] and acks[-1]["revision"] == 2
    with factory() as db:
        assert db.scalar(select(VoiceTurnRow)).revision == 2


def test_unknown_history_query_rejected(voice, factory):
    client, _ = voice
    row = admitted(factory)
    assert client.get(f"/v1/voice/sessions/{row.id}/turns?unexpected=1", headers=auth()).status_code == 422


def test_supervisor_keeps_consuming_snapshots_during_child_shutdown(voice, factory):
    from app.core.config import Settings
    from app.voice_worker.worker import Worker
    from tests.test_voice import FakeBot

    _, daily = voice
    row = admitted(factory)
    data = snapshot(row)
    data = data.model_copy(update=dict(state="CANCELLED", ended_at=now(), error_code="SESSION_ENDED", audio_status="FAILED"))

    class FlushingBot(FakeBot):
        @classmethod
        async def start(cls, payload):
            instance = cls()
            instance.events = asyncio.Queue()
            instance.acked = asyncio.Event()
            instance.events.put_nowait("failed")
            return instance

        async def event(self):
            return await self.events.get()

        async def send(self, payload):
            if payload.get("command") == "turn_ack" and payload["success"]:
                self.acked.set()

        async def stop(self):
            self.events.put_nowait({"event": "turn_snapshot", "snapshot": data.model_dump(mode="json")})
            await asyncio.wait_for(self.acked.wait(), 2)

    asyncio.run(Worker(factory, daily, Settings(), FlushingBot).run_job(*jobs.claim(factory)))
    with factory() as db:
        stored = db.get(VoiceTurnRow, data.id)
        assert stored.state == "CANCELLED" and stored.audio_status == "FAILED"


def test_metadata_retry_budget_reports_failure_without_hanging(monkeypatch):
    from app.voice_worker import persistence

    def unavailable(*args):
        raise RuntimeError("private database detail")

    monkeypatch.setattr(persistence, "save", unavailable)

    async def run():
        session_id = uuid4()
        acks = []

        async def ack(data):
            acks.append(data)

        queue = TurnPersistence(None, session_id, uuid4(), ack, retry_seconds=0)
        item = turns.TurnSnapshot(id=uuid4(), session_id=session_id, sequence=1, revision=1,
                                  state="CAPTURING", started_at=now(), language="en", stt_provider="azure")
        queue.submit(item.model_dump(mode="json"))
        try:
            async with asyncio.timeout(1):
                while not acks:
                    await asyncio.sleep(0.01)
            assert not acks[0]["success"] and not queue.pending
        finally:
            await queue.close()
    asyncio.run(run())


def test_worker_database_waits_are_bounded(factory):
    from sqlalchemy import text

    from app.db.session import session_factory

    worker_factory = session_factory(factory.kw["bind"].url, worker_timeout=3)
    try:
        with worker_factory() as db:
            assert db.scalar(text("SHOW statement_timeout")) == "3s"
            assert db.scalar(text("SHOW lock_timeout")) == "1s"
    finally:
        worker_factory.kw["bind"].dispose()
