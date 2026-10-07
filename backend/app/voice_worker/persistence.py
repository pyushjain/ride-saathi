"""Coalesced, bounded metadata writes; database retries never block media or heartbeats."""

import asyncio
from collections import OrderedDict
from time import monotonic

from app.core.request_logging import event
from app.modules.voice.jobs import LeaseLost
from app.modules.voice.turns import TurnSnapshot, save


class TurnPersistence:
    def __init__(self, factory, session_id, owner, acknowledge, *, retry_seconds=30):
        self.factory, self.session_id, self.owner = factory, session_id, owner
        self.acknowledge, self.retry_seconds = acknowledge, retry_seconds
        self.pending = OrderedDict()
        self.wake = asyncio.Event()
        self.task = asyncio.create_task(self._run())

    def submit(self, data):
        snapshot = TurnSnapshot.model_validate(data)
        if snapshot.session_id != self.session_id:
            raise ValueError("Foreign session snapshot")
        entry = self.pending.get(snapshot.id)
        if entry:
            if snapshot.revision > entry[0].revision:
                self.pending[snapshot.id] = (snapshot, entry[1], entry[2])
        elif len(self.pending) < 64:
            self.pending[snapshot.id] = (snapshot, monotonic(), 0)
        else:
            return False
        self.wake.set()
        return True

    async def _ack(self, snapshot, success):
        try:
            await self.acknowledge(
                {
                    "command": "turn_ack",
                    "turn_id": str(snapshot.id),
                    "revision": snapshot.revision,
                    "success": success,
                }
            )
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass

    async def _run(self):
        while True:
            if not self.pending:
                self.wake.clear()
                await self.wake.wait()
                continue
            key, (snapshot, began, attempt) = next(iter(self.pending.items()))
            try:
                await asyncio.to_thread(
                    save, self.factory, self.session_id, self.owner, snapshot
                )
            except LeaseLost:
                await self._ack(snapshot, False)
                self.pending.pop(key, None)
                # No writes from this supervisor are valid after ownership is lost.
                for item, _, _ in list(self.pending.values()):
                    await self._ack(item, False)
                self.pending.clear()
                return
            except Exception:
                current, _, _ = self.pending[key]
                if monotonic() - began >= self.retry_seconds:
                    self.pending.pop(key, None)
                    await self._ack(current, False)
                    event("voice.turn.db_failed", session_id=str(self.session_id))
                else:
                    self.pending[key] = (current, began, attempt + 1)
                    self.pending.move_to_end(key)
                    event(
                        "voice.turn.db_retry",
                        session_id=str(self.session_id),
                        attempt=attempt + 1,
                    )
                    await asyncio.sleep(min(0.25 * 2 ** min(attempt, 4), 4))
            else:
                if self.pending[key][0].revision == snapshot.revision:
                    self.pending.pop(key)
                await self._ack(snapshot, True)

    async def close(self):
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)
