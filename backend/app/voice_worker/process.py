"""Isolated bot subprocess with private JSON-line IPC and no inherited secrets."""

import asyncio
import json
import os
import sys


class BotProcess:
    def __init__(self, process):
        self.process = process
        self.eof = False
        self.failure = None
        self.send_lock = asyncio.Lock()

    @classmethod
    async def start(cls, payload):
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "app.voice_worker.bot",
            limit=262144,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            # Native SDK diagnostics may contain connection details; suppress them.
            stderr=asyncio.subprocess.DEVNULL,
            # The child needs runtime settings, not the supervisor's DB or provider credentials.
            env={
                key: value
                for key, value in os.environ.items()
                if key
                in {
                    "PATH",
                    "LANG",
                    "LC_ALL",
                    "PYTHONPATH",
                    "SSL_CERT_FILE",
                    "SSL_CERT_DIR",
                }
            },
        )
        bot = cls(process)
        try:
            await bot.send(payload)
        except BaseException:
            await bot.stop()
            raise
        return bot

    async def send(self, payload):
        async with self.send_lock:
            self.process.stdin.write(
                (json.dumps(payload, ensure_ascii=False) + "\n").encode()
            )
            await asyncio.wait_for(self.process.stdin.drain(), 2)

    async def event(self):
        line = await self.process.stdout.readline()
        # EOF means the child died or closed IPC, even if no failure event was emitted.
        if not line:
            self.eof = True
            return "failed"
        try:
            payload = json.loads(line)
            kind = payload.get("event")
            if kind in {"turn_snapshot", "turn_metric", "agent_started", "agent_final", "agent_aborted", "agent_ack"}:
                return payload
            if kind == "failed":
                self.failure = {
                    key: payload[key]
                    for key in ("error_type", "sites")
                    if key in payload
                }
            if kind in {
                "ready",
                "user_joined",
                "user_left",
                "failed",
                "audio_received",
            }:
                return kind
        except (ValueError, AttributeError):
            pass
        return None

    async def stop(self):
        if self.process.returncode is not None:
            return
        try:
            await self.send({"command": "stop"})
            await asyncio.wait_for(self.process.wait(), 13)
        except (TimeoutError, BrokenPipeError, ConnectionResetError):
            if self.process.returncode is None:
                self.process.kill()
            await self.process.wait()
