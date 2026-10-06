"""One supervisor, bounded child processes, durable PostgreSQL jobs."""

import asyncio
import signal
from contextlib import suppress
from time import monotonic

import httpx

from app.core.config import Settings
from app.core.request_logging import configure_request_logging, event
from app.db.models.voice_session import TERMINAL
from app.db.session import session_factory
from app.integrations.daily import DailyClient, DailyError
from app.integrations.http_logging import LoggingTransport
from app.modules.voice import jobs
from app.voice_worker.process import BotProcess

HEARTBEAT_SECONDS = 5


class Worker:
    def __init__(self, factory, daily, settings, bot_factory=BotProcess):
        self.factory, self.daily, self.settings = factory, daily, settings
        self.bot_factory = bot_factory

    async def run_job(self, session_id, owner):
        def update(operation=None, *, renew=False):
            return jobs.update(self.factory, session_id, owner, operation, renew=renew)

        bot = None
        heartbeat = None
        event_task = None
        current_task = asyncio.current_task()
        lost = False

        async def beat():
            nonlocal lost
            try:
                while True:
                    await asyncio.sleep(HEARTBEAT_SECONDS)
                    update(renew=True)
                    if bot:
                        await bot.send({"command": "ping"})
            except Exception:
                # Stop the local child if lease renewal or its control pipe fails.
                lost = True
                current_task.cancel()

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
                        }
                    )
                    event("voice.bot.started", session_id=str(session_id))
            if bot:
                event_task = asyncio.create_task(bot.event())
                while row.status not in TERMINAL and row.status != "STOPPING":
                    done, _ = await asyncio.wait({event_task}, timeout=0.5)
                    if done:
                        kind = event_task.result()
                        if kind == "audio_received":
                            event(
                                "voice.bot.audio_received", session_id=str(session_id)
                            )
                        elif kind:
                            row = update(jobs.bot_event(kind))
                            diagnostic = getattr(bot, "failure", None) or {}
                            event(
                                "voice.bot." + kind,
                                session_id=str(session_id),
                                error_type=diagnostic.get("error_type"),
                            )
                        event_task = asyncio.create_task(bot.event())
                    row = update()
            # No bot should exist for a terminal/cancelled session.
            if bot:
                await bot.stop()
                bot = None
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
            for task in (heartbeat, event_task):
                if task:
                    task.cancel()
                    with suppress(asyncio.CancelledError, Exception):
                        await task
            if bot:
                await bot.stop()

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
    factory = session_factory(settings.database_url)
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
