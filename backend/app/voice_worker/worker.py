"""One supervisor, bounded child processes, durable PostgreSQL jobs."""

import asyncio
import logging
import signal
from contextlib import suppress
from dataclasses import asdict
from time import monotonic

import httpx

from app.core.config import Settings
from app.core.request_logging import configure_request_logging, event
from app.db.models.voice_session import TERMINAL
from app.db.session import session_factory
from app.integrations.daily import DailyClient, DailyError
from app.integrations.http_logging import LoggingTransport
from app.modules.voice import jobs
from app.voice_worker.persistence import TurnPersistence
from app.voice_worker.process import BotProcess
from app.voice_worker.stt_config import STTConfig

HEARTBEAT_SECONDS = 5


class Worker:
    def __init__(self, factory, daily, settings, bot_factory=BotProcess):
        self.factory, self.daily, self.settings = factory, daily, settings
        self.bot_factory = bot_factory
        self.tts_config = None
        if settings.voice_tts_enabled:
            from app.voice_worker.tts_config import TTSConfig
            if not settings.voice_agent_enabled:
                raise ValueError('TTS requires the ride agent')
            if min(settings.tts_rate_limit_per_minute, settings.tts_global_rate_limit_per_minute) < 1:
                raise ValueError('TTS rate limits must be positive')
            self.tts_config = TTSConfig(settings.azure_speech_key, settings.azure_speech_region,
                settings.azure_speech_endpoint, settings.tts_timeout_seconds,
                settings.tts_voice_en, settings.tts_voice_hi, settings.tts_voice_te)
            self.tts_config.validate()
        self.stt_config = None
        if settings.voice_agent_enabled:
            from app.integrations.llm.azure import validate_settings
            validate_settings(settings)
            if not settings.voice_stt_enabled or settings.voice_smoke_mode:
                raise ValueError('The ride agent requires STT enabled and smoke mode disabled')
        if settings.voice_stt_enabled:
            self.stt_config = STTConfig(
                settings.azure_speech_key,
                settings.azure_speech_region,
                settings.r2_endpoint,
                settings.r2_bucket,
                settings.r2_access_key_id,
                settings.r2_secret_access_key,
                settings.voice_vad_stop_seconds,
            )
            self.stt_config.validate()
        # A connected Daily room can still have transcription deliberately disabled.
        # Report the effective mode so missing turns are distinguishable from STT failures.
        stt_active = self.stt_config is not None and not settings.voice_smoke_mode
        event(
            "voice.worker.configured",
            level=logging.INFO if stt_active else logging.WARNING,
            stt_enabled=stt_active,
            smoke_mode=settings.voice_smoke_mode,
            agent_enabled=settings.voice_agent_enabled,
            tts_enabled=settings.voice_tts_enabled,
        )

    async def run_job(self, session_id, owner):
        def update(operation=None, *, renew=False):
            return jobs.update(self.factory, session_id, owner, operation, renew=renew)

        bot = None
        heartbeat = None
        event_task = None
        reader_task = None
        persistence = None
        agent = None
        agent_client = None
        lifecycle = asyncio.Queue(maxsize=64)
        current_task = asyncio.current_task()
        lost = False
        draining = False

        async def beat():
            nonlocal lost
            try:
                while True:
                    await asyncio.sleep(HEARTBEAT_SECONDS)
                    update(renew=True)
                    if bot and not draining:
                        await bot.send({"command": "ping"})
            except Exception:
                # Stop the local child if lease renewal or its control pipe fails.
                lost = True
                current_task.cancel()

        async def read_events():
            while True:
                item = await bot.event()
                if isinstance(item, dict):
                    if item.get("event") in {"agent_started", "agent_final", "agent_aborted"} and agent:
                        agent.offer(item)
                    elif item.get("event") == "agent_ack" and agent:
                        await agent.acknowledge(item["response_id"])
                    elif item.get("event") == "turn_snapshot":
                        if not persistence.submit(item["snapshot"]):
                            await bot.send(
                                {
                                    "command": "turn_ack",
                                    "turn_id": item["snapshot"]["id"],
                                    "revision": item["snapshot"]["revision"],
                                    "success": False,
                                }
                            )
                    elif item.get("event") == "turn_metric":
                        # Metric names/values come from a fixed vocabulary, never arbitrary SDK text.
                        from app.voice_worker.stt_pipeline import METRICS

                        if item.get("name") in METRICS and type(item.get("value")) in (
                            int,
                            float,
                        ):
                            event(
                                "voice.turn." + item["name"],
                                session_id=str(session_id),
                                value=item["value"],
                            )
                elif item:
                    await lifecycle.put(item)
                    if getattr(bot, "eof", False):
                        return

        async def stop_bot():
            nonlocal bot, persistence, reader_task, draining, agent, agent_client
            draining = True
            if agent:
                await agent.close()
                agent = None
            if agent_client:
                await agent_client.aclose()
                agent_client = None
            if bot:
                # Keep draining snapshots and sending acknowledgements while the child flushes.
                await bot.stop()
            if reader_task:
                reader_task.cancel()
                await asyncio.gather(reader_task, return_exceptions=True)
                reader_task = None
            if persistence:
                await persistence.close()
                persistence = None
            bot = None

        try:
            heartbeat = asyncio.create_task(beat())
            row = update()
            if row.status == "CREATED":
                url = await self.daily.ensure_room(
                    row.transport_room_name, row.expires_at
                )
                row = update(jobs.provisioned(url))
            if row.status == "STARTING":
                # Bot credentials travel only through private IPC, never through the API response.
                token = await self.daily.token(
                    row.transport_room_name, row.expires_at, "bot-" + row.id.hex
                )
                row = update(jobs.mark_launched)
                if row.status == "STARTING":
                    bot = await self.bot_factory.start(
                        {
                            "room_url": row.transport_room_url,
                            "token": token,
                            "context": {
                                "session_id": str(row.id),
                                "user_id": str(row.user_id),
                                "language": row.language,
                                "location": row.location,
                            },
                            "smoke_mode": self.settings.voice_smoke_mode,
                            "agent_enabled": self.settings.voice_agent_enabled,
                            "tts": asdict(self.tts_config) if self.tts_config else None,
                            "stt": (
                                asdict(self.stt_config)
                                if self.stt_config
                                and not self.settings.voice_smoke_mode
                                else None
                            ),
                        }
                    )
                    event("voice.bot.started", session_id=str(session_id))
            if bot:
                if self.settings.voice_agent_enabled:
                    from app.modules.agent.coordinator import AgentCoordinator
                    agent_client = httpx.AsyncClient(transport=LoggingTransport(), follow_redirects=False)
                    agent = AgentCoordinator(self.factory, session_id, owner, self.settings, agent_client, bot.send,
                                             on_failure=lambda: lifecycle.put_nowait("failed"))
                persistence = TurnPersistence(self.factory, session_id, owner, bot.send)
                reader_task = asyncio.create_task(read_events())
                event_task = asyncio.create_task(lifecycle.get())
                while row.status not in TERMINAL and row.status != "STOPPING":
                    done, _ = await asyncio.wait({event_task, reader_task}, timeout=0.5)
                    if reader_task in done and reader_task.exception():
                        raise reader_task.exception()
                    if event_task in done:
                        kind = event_task.result()
                        if kind == "audio_received":
                            event(
                                "voice.bot.audio_received", session_id=str(session_id)
                            )
                        elif kind:
                            row = update(jobs.bot_event(kind))
                            if agent and kind in ("user_joined", "user_left"):
                                await agent.participant(kind == "user_joined")
                            diagnostic = getattr(bot, "failure", None) or {}
                            event(
                                "voice.bot." + kind,
                                session_id=str(session_id),
                                error_type=diagnostic.get("error_type"),
                            )
                        event_task = asyncio.create_task(lifecycle.get())
                    row = update()
            # No bot should exist for a terminal/cancelled session.
            await stop_bot()
            await self.cleanup(session_id, owner)
        except DailyError as error:
            try:

                def failed(row, job, error=error):
                    # Provisioning can retry before launch; a launched conversation cannot restart.
                    if not error.retryable or job.attempts >= 3 or job.launched:
                        jobs.stop("PROVIDER_FAILED")(row, job)
                    elif row.status not in TERMINAL and row.status != "STOPPING":
                        jobs.retry(row, job)

                row = update(failed)
                if row.status in TERMINAL or row.status == "STOPPING":
                    await self.cleanup(session_id, owner)
            except jobs.LeaseLost:
                pass
        except jobs.LeaseLost:
            pass
        except asyncio.CancelledError:
            if not lost:
                with suppress(Exception):
                    update(jobs.stop("WORKER_SHUTDOWN"))
            raise
        except Exception as error:
            event(
                "voice.worker.failed",
                session_id=str(session_id),
                error_type=type(error).__name__,
            )
            with suppress(Exception):
                update(jobs.stop("WORKER_ERROR"))
        finally:
            # Ownership renewal remains active during the bounded graceful drain.
            await stop_bot()
            for task in (heartbeat, event_task):
                if task:
                    task.cancel()
                    with suppress(asyncio.CancelledError, Exception):
                        await task

    async def cleanup(self, session_id, owner):
        row = jobs.update(self.factory, session_id, owner)
        try:
            await self.daily.cleanup(
                row.transport_room_name, ["user-" + row.id.hex, "bot-" + row.id.hex]
            )
        except DailyError:
            # Leave cleanup durable and retryable; do not mark the job done on provider failure.
            jobs.update(self.factory, session_id, owner, jobs.cleanup_retry)
            event("voice.cleanup.retry", session_id=str(session_id))
        else:
            jobs.update(self.factory, session_id, owner, jobs.cleaned)
            event("voice.session.closed", session_id=str(session_id))

    async def run(self, shutdown):
        tasks = set()
        last_sweep = 0
        try:
            while not shutdown.is_set():
                if monotonic() - last_sweep >= 5:
                    try:
                        jobs.sweep(self.factory)
                    except Exception as error:
                        event(
                            "voice.worker.sweep_failed", error_type=type(error).__name__
                        )
                    last_sweep = monotonic()
                finished = {task for task in tasks if task.done()}
                for task in finished:
                    with suppress(asyncio.CancelledError, Exception):
                        task.result()
                tasks -= finished
                if len(tasks) < self.settings.voice_worker_capacity:
                    try:
                        claimed = jobs.claim(self.factory)
                    except Exception as error:
                        event(
                            "voice.worker.poll_failed", error_type=type(error).__name__
                        )
                        claimed = None
                    if claimed:
                        tasks.add(asyncio.create_task(self.run_job(*claimed)))
                        continue
                with suppress(TimeoutError):
                    await asyncio.wait_for(shutdown.wait(), 0.5)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


async def main():
    configure_request_logging()
    settings = Settings()
    if (
        not settings.database_url
        or not settings.daily_key
        or settings.voice_worker_capacity < 1
    ):
        raise SystemExit(
            "Worker requires DATABASE_URL, DAILY_API_KEY and positive VOICE_WORKER_CAPACITY."
        )
    factory = session_factory(settings.database_url, worker_timeout=3)
    shutdown = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig, shutdown.set)
    try:
        async with httpx.AsyncClient(
            transport=LoggingTransport(), follow_redirects=False
        ) as client:
            await Worker(
                factory, DailyClient(settings.daily_key, client), settings
            ).run(shutdown)
    finally:
        factory.kw["bind"].dispose()


if __name__ == "__main__":
    asyncio.run(main())
