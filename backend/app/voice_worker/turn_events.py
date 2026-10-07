"""Versioned, bounded Daily messages; transport failure never blocks recognition."""

import asyncio
import json
from collections import OrderedDict


def messages(kind, *, session_id, turn_id=None, sequence=0, revision=0, **fields):
    base = dict(version=1, type=kind, session_id=str(session_id),
                turn_id=str(turn_id) if turn_id else None, sequence=sequence, revision=revision)
    text = fields.pop("text", None)
    if text is None:
        return [{**base, **fields}]
    # Split by code point, measuring UTF-8 bytes rather than character count.
    pieces, chars, size = [], [], 0
    for char in text:
        length = len(json.dumps(char, ensure_ascii=False).encode()) - 2
        if size + length > 2800:
            pieces.append("".join(chars))
            chars, size = [], 0
        chars.append(char)
        size += length
    pieces.append("".join(chars))
    return [{**base, **fields, "text": value, "chunk_index": i, "chunk_count": len(pieces)}
            for i, value in enumerate(pieces)]


class ClientEvents:
    def __init__(self, send, metric):
        self.send, self.metric = send, metric
        self.queue = asyncio.Queue(maxsize=128)
        self.partials = OrderedDict()
        self.task = asyncio.create_task(self._run())

    def emit(self, kind, **fields):
        item = (kind, fields)
        key = fields.get("turn_id")
        if kind == "transcript.partial":
            self.partials[key] = item
            return
        # A stale partial must never replace a terminal revision.
        if kind in {"transcript.final", "turn.failed"}:
            self.partials.pop(key, None)
        try:
            self.queue.put_nowait(item)
        except asyncio.QueueFull:
            self.metric("client_events_dropped", 1)

    async def _run(self):
        while True:
            queued = True
            try:
                kind, fields = await asyncio.wait_for(self.queue.get(), 0.1)
            except TimeoutError:
                queued = False
                if not self.partials:
                    continue
                _, (kind, fields) = self.partials.popitem(last=False)
            try:
                for message in messages(kind, **fields):
                    assert len(json.dumps(message, ensure_ascii=False).encode()) < 4096
                    await asyncio.wait_for(self.send(message), 1)
            except Exception:
                self.metric("client_events_dropped", 1)
            finally:
                if queued:
                    self.queue.task_done()

    async def close(self):
        # Give final/persistence messages a bounded opportunity to leave before Daily teardown.
        try:
            await asyncio.wait_for(self.queue.join(), 1)
        except TimeoutError:
            pass
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)
