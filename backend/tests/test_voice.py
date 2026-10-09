import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.core.config import Settings
from app.db.base import now
from app.db.models.user import UserRow
from app.db.models.voice_session import VoiceJobRow, VoiceSessionRow
from app.integrations.daily import DailyError
from app.modules.voice import jobs, service
from app.modules.voice.schemas import CreateSession
from app.voice_worker.worker import Worker
from tests.conftest import auth, bootstrap
from tests.test_contract import validate_payload


class FakeDaily:
    def __init__(self):
        self.rooms = []
        self.tokens = []
        self.cleanups = []
        self.fail_cleanup = False
        self.fail_room = False

    async def ensure_room(self, name, expiry):
        self.rooms.append(name)
        if self.fail_room:
            raise DailyError()
        return "https://fixture.daily.co/" + name

    async def token(self, name, expiry, identity):
        self.tokens.append((name, expiry, identity))
        return "fixture-token-" + identity

    async def cleanup(self, name, identities):
        self.cleanups.append((name, identities))
        if self.fail_cleanup:
            raise DailyError()


def body():
    return {
        "location": {
            "latitude": 17.4,
            "longitude": 78.4,
            "accuracy_m": 25,
            "captured_at": now().isoformat(),
        }
    }


@pytest.fixture
def voice(client, factory):
    bootstrap(client)
    with factory.begin() as db:
        user = db.scalar(select(UserRow).where(UserRow.firebase_uid == "alice"))
        user.onboarding_step = "completed"
        user.onboarding_completed_at = now()
    daily = FakeDaily()
    client.app.state.daily = daily
    client.app.state.settings.voice_provision_wait = 0
    return client, daily


def admitted(factory, request=None, key=None):
    with factory() as db:
        return service.admit(
            db, "alice", key or uuid4(), CreateSession.model_validate(request or body())
        )[0]


def test_create_pending_replay_and_ownership(voice, factory):
    client, daily = voice
    payload, key = body(), str(uuid4())
    headers = {**auth(), "Idempotency-Key": key}
    pending = client.post("/v1/voice/sessions", json=payload, headers=headers)
    assert pending.status_code == 503
    validate_payload("ErrorResponse", pending.json())
    assert pending.headers["Retry-After"] == "2"
    session_id = UUID(pending.json()["error"]["details"]["session_id"])
    claim = jobs.claim(factory)
    assert claim[0] == session_id
    row = jobs.update(factory, *claim, jobs.provisioned("https://fixture.daily.co/room"))
    replay = client.post("/v1/voice/sessions", json=payload, headers=headers)
    assert replay.status_code == 200
    validate_payload("SessionCredentials", replay.json())
    assert replay.json()["status"] == "STARTING"
    assert replay.json()["transport"]["token"].startswith("fixture-token-user-")
    assert daily.tokens[0][1] == row.expires_at
    assert (
        client.post(
            "/v1/voice/sessions",
            json={"location": {**payload["location"], "latitude": 18}},
            headers=headers,
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/v1/voice/sessions", json=payload, headers={**auth(), "Idempotency-Key": str(uuid4())}
        ).json()["error"]["code"]
        == "VOICE_SESSION_ALREADY_ACTIVE"
    )
    status = client.get(f"/v1/voice/sessions/{session_id}", headers=auth())
    validate_payload("SessionStatus", status.json())
    assert "location" not in status.json() and "transport" not in status.json()
    bootstrap(client, "bob")
    assert client.get(f"/v1/voice/sessions/{session_id}", headers=auth("bob")).status_code == 404
    assert (
        client.post(
            f"/v1/voice/sessions/{session_id}/end", json={}, headers=auth("bob")
        ).status_code
        == 404
    )
    end = client.post(f"/v1/voice/sessions/{session_id}/end", json={}, headers=auth())
    assert end.status_code == 200
    assert end.json()["status"] == "ENDED"
    validate_payload("SessionStatus", end.json())
    assert client.post("/v1/voice/sessions", json=payload, headers=headers).status_code == 409
    jobs.update(factory, *claim, jobs.cleaned)
    ended = client.post(f"/v1/voice/sessions/{session_id}/end", json={}, headers=auth())
    assert ended.status_code == 200
    assert ended.json()["end_reason"] == "USER_ENDED"


def test_first_response_201_after_worker_provisions(voice, factory):
    client, _ = voice
    client.app.state.settings.voice_provision_wait = 3

    async def provision():
        for _ in range(100):
            claim = jobs.claim(factory)
            if claim:
                jobs.update(factory, *claim, jobs.provisioned("https://fixture.daily.co/room"))
                return
            await asyncio.sleep(0.01)
        raise AssertionError("No job")

    with ThreadPoolExecutor() as pool:
        future = pool.submit(asyncio.run, provision())
        response = client.post(
            "/v1/voice/sessions", json=body(), headers={**auth(), "Idempotency-Key": str(uuid4())}
        )
        future.result()
    assert response.status_code == 201
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize(
    "field,value",
    [
        ("latitude", 91),
        ("longitude", -181),
        ("latitude", "17.4"),
        ("accuracy_m", -1),
        ("accuracy_m", 201),
        ("accuracy_m", None),
        ("captured_at", "2026-01-01T00:00:00"),
        ("unknown", 1),
        ("captured_at", 1791212400),
        ("captured_at", "1791212400"),
    ],
)
def test_location_validation(voice, field, value):
    client, _ = voice
    payload = body()
    payload["location"][field] = value
    response = client.post(
        "/v1/voice/sessions", json=payload, headers={**auth(), "Idempotency-Key": str(uuid4())}
    )
    assert response.status_code == 422


@pytest.mark.parametrize("seconds", [-121, 31])
def test_location_freshness(voice, seconds):
    client, _ = voice
    payload = body()
    payload["location"]["captured_at"] = (now() + timedelta(seconds=seconds)).isoformat()
    assert (
        client.post(
            "/v1/voice/sessions", json=payload, headers={**auth(), "Idempotency-Key": str(uuid4())}
        ).status_code
        == 422
    )


def test_auth_onboarding_config_and_headers(client):
    client.app.state.daily = FakeDaily()
    headers = {**auth(), "Idempotency-Key": str(uuid4())}
    assert (
        client.post(
            "/v1/voice/sessions", json=body(), headers={"Idempotency-Key": str(uuid4())}
        ).status_code
        == 401
    )
    assert client.post("/v1/voice/sessions", json=body(), headers=headers).status_code == 404
    bootstrap(client)
    assert (
        client.post("/v1/voice/sessions", json=body(), headers=headers).json()["error"]["code"]
        == "ONBOARDING_INCOMPLETE"
    )
    assert client.post("/v1/voice/sessions", json=body(), headers=auth()).status_code == 422
    client.app.state.daily = None
    assert client.post("/v1/voice/sessions", json=body(), headers=headers).status_code == 503


def test_concurrent_admission_and_claim(voice, factory):
    payload, key = body(), uuid4()
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(lambda _: admitted(factory, payload, key), range(6)))
        claims = list(pool.map(lambda _: jobs.claim(factory), range(6)))
    assert len({row.id for row in rows}) == 1
    assert sum(claim is not None for claim in claims) == 1
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(VoiceSessionRow)) == 1
        assert db.scalar(select(func.count()).select_from(VoiceJobRow)) == 1


def test_replay_does_not_recheck_freshness_or_change_language(voice, factory, monkeypatch):
    payload, key = body(), uuid4()
    original = admitted(factory, payload, key)
    monkeypatch.setattr(service, "now", lambda: original.created_at + timedelta(minutes=3))
    with factory.begin() as db:
        user = db.get(UserRow, original.user_id)
        user.preferred_language = "en"
    replay = admitted(factory, payload, key)
    assert replay.id == original.id
    assert replay.language == "te"
    assert replay.expires_at == original.expires_at


def test_leave_ends_immediately_and_allows_new_session(voice, factory):
    row = admitted(factory)
    claim = jobs.claim(factory)
    jobs.update(factory, *claim, jobs.provisioned("https://fixture.daily.co/room"))
    jobs.update(factory, *claim, jobs.mark_launched)
    jobs.update(factory, *claim, jobs.bot_event("user_joined"))
    active = jobs.update(factory, *claim, jobs.bot_event("ready"))
    assert active.status == "ACTIVE"
    assert active.started_at is not None
    stopped = jobs.update(factory, *claim, jobs.bot_event("user_left"))
    assert stopped.status == "ENDED" and stopped.end_reason == "USER_DISCONNECTED"
    assert stopped.ended_at is not None
    assert not stopped.user_present
    for kind in ("user_joined", "ready", "failed"):
        late = jobs.update(factory, *claim, jobs.bot_event(kind))
        assert late.status == "ENDED"
        assert late.ended_at == stopped.ended_at
        assert not late.user_present
    replacement = admitted(factory)
    assert replacement.id != row.id
    with factory() as db:
        assert not db.get(VoiceJobRow, row.id).done


def test_lease_fences_stale_worker_and_never_relaunches(voice, factory):
    row = admitted(factory)
    first = jobs.claim(factory)
    jobs.update(factory, *first, jobs.provisioned("https://fixture.daily.co/room"))
    jobs.update(factory, *first, jobs.mark_launched)
    with factory.begin() as db:
        db.get(VoiceJobRow, row.id).lease_until = now() - timedelta(seconds=1)
    second = jobs.claim(factory)
    assert second[1] != first[1]
    with pytest.raises(jobs.LeaseLost):
        jobs.update(factory, *first, jobs.bot_event("ready"))
    restored = jobs.update(factory, *second)
    assert restored.status == "STOPPING" and restored.end_reason == "WORKER_LOST"


@pytest.mark.parametrize(
    "status,reason", [("CREATED", "STARTUP_TIMEOUT"), ("READY", "USER_NO_SHOW")]
)
def test_queued_deadlines(voice, factory, status, reason):
    row = admitted(factory)
    with factory.begin() as db:
        stored = db.get(VoiceSessionRow, row.id)
        stored.status = status
        stored.created_at = now() - timedelta(seconds=61)
        if status == "READY":
            stored.bot_ready_at = stored.created_at
    jobs.sweep(factory)
    with factory() as db:
        stored = db.get(VoiceSessionRow, row.id)
        assert stored.status == "STOPPING" and stored.end_reason == reason


def test_hard_expiry_releases_slot_even_when_cleanup_fails(voice, factory):
    _, daily = voice
    row = admitted(factory)
    with factory.begin() as db:
        stored = db.get(VoiceSessionRow, row.id)
        stored.created_at = now() - timedelta(minutes=11)
        stored.expires_at = now() - timedelta(seconds=1)
    jobs.sweep(factory)
    daily.fail_cleanup = True
    asyncio.run(Worker(factory, daily, Settings()).run_job(*jobs.claim(factory)))
    with factory() as db:
        assert db.get(VoiceSessionRow, row.id).status == "EXPIRED"
        job = db.get(VoiceJobRow, row.id)
        assert not job.done and job.cleanup_attempts == 1
    assert admitted(factory).id != row.id


class FakeBot:
    payloads = []
    stopped = False

    @classmethod
    async def start(cls, payload):
        cls.payloads.append(payload)
        instance = cls()
        instance.events = iter(["ready", "user_joined", "audio_received", "failed"])
        return instance

    async def event(self):
        try:
            return next(self.events)
        except StopIteration:
            await asyncio.sleep(100)

    async def send(self, payload):
        pass

    async def stop(self):
        type(self).stopped = True


def test_worker_pipeline_handoff_crash_and_cleanup(voice, factory):
    _, daily = voice
    row = admitted(factory)
    worker = Worker(factory, daily, Settings(), FakeBot)
    claim = jobs.claim(factory)
    asyncio.run(worker.run_job(*claim))
    payload = FakeBot.payloads[-1]
    assert payload["context"]["location"] == row.location
    assert payload["context"]["language"] == "te"
    assert payload["token"].startswith("fixture-token-bot-")
    assert FakeBot.stopped
    assert len(daily.rooms) == len(daily.cleanups) == 1
    with factory() as db:
        stored = db.get(VoiceSessionRow, row.id)
        assert stored.status == "FAILED" and stored.end_reason == "BOT_FAILED"
        assert db.get(VoiceJobRow, row.id).done
    with pytest.raises(jobs.LeaseLost):
        jobs.update(factory, *claim)


def test_cancel_before_start_skips_room_and_bot(voice, factory):
    _, daily = voice
    row = admitted(factory)
    with factory() as db:
        service.get_owned(db, "alice", row.id, end=True)
    asyncio.run(Worker(factory, daily, Settings(), FakeBot).run_job(*jobs.claim(factory)))
    assert not daily.rooms and not daily.tokens
    with factory() as db:
        assert db.get(VoiceSessionRow, row.id).status == "ENDED"


def test_provider_retries_are_bounded(voice, factory):
    _, daily = voice
    row = admitted(factory)
    daily.fail_room = True
    worker = Worker(factory, daily, Settings(), FakeBot)
    for _ in range(3):
        asyncio.run(worker.run_job(*jobs.claim(factory)))
        with factory.begin() as db:
            db.get(VoiceJobRow, row.id).available_at = now()
    with factory() as db:
        assert db.get(VoiceSessionRow, row.id).status == "FAILED"
        assert db.get(VoiceJobRow, row.id).done
    assert len(daily.rooms) == 3


def test_cleanup_failure_releases_slot_and_retry_finishes(voice, factory):
    _, daily = voice
    row = admitted(factory)
    daily.fail_cleanup = True
    with factory() as db:
        service.get_owned(db, "alice", row.id, end=True)
    worker = Worker(factory, daily, Settings(), FakeBot)
    asyncio.run(worker.run_job(*jobs.claim(factory)))
    with factory() as db:
        assert db.get(VoiceSessionRow, row.id).status == "ENDED"
        assert not db.get(VoiceJobRow, row.id).done
    replacement = admitted(factory)
    assert replacement.id != row.id
    daily.fail_cleanup = False
    with factory.begin() as db:
        db.get(VoiceJobRow, row.id).available_at = now() - timedelta(seconds=1)
    asyncio.run(worker.run_job(*jobs.claim(factory)))
    with factory() as db:
        assert db.get(VoiceSessionRow, replacement.id).status == "CREATED"
        assert db.get(VoiceSessionRow, row.id).status == "ENDED"
        assert db.get(VoiceJobRow, row.id).done


def test_failed_heartbeat_stops_child_and_fences_recovery(voice, factory, monkeypatch):
    from app.voice_worker import worker as worker_module

    _, daily = voice
    row = admitted(factory)
    original_update = jobs.update

    class WaitingBot(FakeBot):
        stopped = False

        async def event(self):
            await asyncio.sleep(100)

    def lose_lease(*args, **kwargs):
        if kwargs.get("renew"):
            raise jobs.LeaseLost()
        return original_update(*args, **kwargs)

    monkeypatch.setattr(worker_module, "HEARTBEAT_SECONDS", 0.01)
    monkeypatch.setattr(jobs, "update", lose_lease)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(Worker(factory, daily, Settings(), WaitingBot).run_job(*jobs.claim(factory)))
    assert WaitingBot.stopped
    with factory.begin() as db:
        db.get(VoiceJobRow, row.id).lease_until = now() - timedelta(seconds=1)
    recovered = jobs.claim(factory)
    assert original_update(factory, *recovered).end_reason == "WORKER_LOST"


@pytest.mark.parametrize("status", ["STARTING", "READY", "ACTIVE"])
def test_leave_closes_without_grace_period_and_ignores_late_callbacks(status):
    stamp = now()
    row = VoiceSessionRow(
        status=status, created_at=stamp, updated_at=stamp,
        expires_at=stamp + timedelta(minutes=10),
        bot_ready_at=stamp if status != "STARTING" else None,
        user_present=True,
    )
    job = VoiceJobRow(done=False)
    jobs.bot_event("user_left")(row, job)
    assert row.status == "ENDED"
    assert row.end_reason == "USER_DISCONNECTED"
    assert row.ended_at is not None
    assert not row.user_present
    assert not job.done
    ended_at = row.ended_at
    for kind in ("ready", "user_joined", "failed", "user_left"):
        jobs.bot_event(kind)(row, job)
        assert row.status == "ENDED"
        assert row.ended_at == ended_at
        assert not row.user_present


def test_sweep_closes_preexisting_disconnected_session_without_waiting():
    stamp = now()
    row = VoiceSessionRow(
        status="ACTIVE", created_at=stamp, updated_at=stamp,
        expires_at=stamp + timedelta(minutes=10),
        disconnected_at=stamp, user_present=False,
    )
    jobs.enforce_deadlines(row, stamp)
    assert row.status == "ENDED"
    assert row.end_reason == "USER_DISCONNECTED"
