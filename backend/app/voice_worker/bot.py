"""Daily audio bot with optional streaming STT and independent turn persistence."""

import asyncio
import json
import math
import os
import struct
import sys
import traceback
from dataclasses import dataclass
from uuid import UUID

from app.modules.voice.schemas import Location


@dataclass(frozen=True)
class SessionContext:
    """Immutable admission data shared with pipeline processors, including future LLM tools."""

    session_id: UUID
    user_id: UUID
    language: str
    latitude: float
    longitude: float
    accuracy_m: float
    captured_at: str

    @classmethod
    def parse(cls, data):
        location = Location.model_validate(data["location"])
        if data["language"] not in {"en", "hi", "te"}:
            raise ValueError("Invalid language")
        return cls(
            UUID(data["session_id"]),
            UUID(data["user_id"]),
            data["language"],
            location.latitude,
            location.longitude,
            location.accuracy_m,
            location.model_dump(mode="json")["captured_at"],
        )


def tone():
    # 250ms, 440Hz, mono signed 16-bit PCM at 24kHz; modest amplitude.
    return b"".join(
        struct.pack("<h", int(2000 * math.sin(2 * math.pi * 440 * i / 24000))) for i in range(6000)
    )


async def run_bot(payload, reader, emit):
    # Suppress SDK loguru output before importing the transport; IPC is the only output.
    from loguru import logger

    logger.remove()
    from pipecat.frames.frames import InputAudioRawFrame, OutputAudioRawFrame
    from pipecat.pipeline.pipeline import Pipeline
    from pipecat.pipeline.worker import PipelineParams, PipelineWorker
    from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
    from pipecat.transports.daily.transport import DailyParams, DailyTransport
    from pipecat.workers.runner import WorkerRunner

    context = SessionContext.parse(payload["context"])
    smoke_mode = payload.get("smoke_mode", False)
    # Only the opt-in smoke harness sets this; API jobs always use the user identity.
    peer_prefix = "bot-" if smoke_mode and payload.get("smoke_client", False) else "user-"
    transport = DailyTransport(
        payload["room_url"],
        payload["token"],
        "Ride Saathi",
        DailyParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            audio_out_10ms_chunks=2,
            video_in_enabled=False,
            video_out_enabled=False,
            camera_out_enabled=False,
            transcription_enabled=False,
        ),
    )

    runtime = None
    tts = None
    sequence = 0
    def allocate():
        nonlocal sequence
        sequence += 1
        return sequence
    def speech_started(sequence):
        if tts:
            tts.interrupt(sequence=sequence)

    if payload.get("stt") and not smoke_mode:
        from app.voice_worker.stt_pipeline import STTRuntime

        runtime = STTRuntime(context, payload["stt"], transport, emit, agent_enabled=payload.get("agent_enabled", False),
                             allocate=allocate, speech_started=speech_started,
                             barge_in=lambda: tts.interrupt() if tts else None)

    class ContextProcessor(FrameProcessor):
        def __init__(self):
            super().__init__()
            self.context = context
            self.detected_audio = False

        async def process_frame(self, frame, direction=FrameDirection.DOWNSTREAM):
            await super().process_frame(frame, direction)
            if isinstance(frame, InputAudioRawFrame):
                # Log the first non-silent input once, without exposing audio or transcripts.
                if not self.detected_audio and any(frame.audio):
                    self.detected_audio = True
                    emit("audio_received")
                if runtime:
                    await runtime.audio(frame)
                # User audio is consumed, never echoed to the Daily output.
                return
            await self.push_frame(frame, direction)

    processor = ContextProcessor()
    from app.voice_worker.tts_output import TTSOutputBridge
    bridge = TTSOutputBridge(processor)

    if runtime and payload.get('tts'):
        from app.integrations.tts.azure import AzureTTS
        from app.voice_worker.tts_config import TTSConfig
        from app.voice_worker.tts_runtime import TTSRuntime
        config = TTSConfig(**payload['tts'])
        tts = TTSRuntime(context, config, AzureTTS(config), runtime.storage, allocate,
                         runtime.events.emit, lambda snapshot: emit('turn_snapshot', snapshot=snapshot),
                         bridge.output, bridge.flush, runtime.metric)
        runtime.assistant = tts

    pipeline = Pipeline([transport.input(), processor, transport.output(), bridge.observer])
    worker = PipelineWorker(
        pipeline,
        params=PipelineParams(audio_in_sample_rate=16000, audio_out_sample_rate=24000),
        enable_rtvi=False,
        idle_timeout_secs=None,
        app_resources=context,
        enable_turn_tracking=False,
    )
    runner = WorkerRunner(handle_sigint=False)
    participants = set()

    async def joined(participant):
        # Trust the token-bound Daily identity, not a client-controlled display name.
        if participant.get("info", {}).get("userId") != peer_prefix + context.session_id.hex:
            return
        participant_id = participant.get("id")
        if participant_id in participants:
            return
        was_empty = not participants
        participants.add(participant_id)
        if runtime:
            runtime.participants.add(participant_id)
        if was_empty:
            if tts:
                tts.present = True
            emit("user_joined")
            if smoke_mode:
                await worker.queue_frame(OutputAudioRawFrame(tone(), 24000, 1))

    @transport.event_handler("on_joined")
    async def on_joined(_transport, data):
        emit("ready")
        # The user can be in the room before the bot joins.
        for participant in transport.participants().values():
            if isinstance(participant, dict):
                await joined(participant)

    @transport.event_handler("on_participant_joined")
    async def on_participant_joined(_transport, participant):
        await joined(participant)

    @transport.event_handler("on_participant_left")
    async def on_participant_left(_transport, participant, reason):
        if participant.get("id") in participants:
            participants.remove(participant["id"])
            if runtime:
                runtime.participants.discard(participant["id"])
                if not participants:
                    runtime.disconnected()
            if not participants:
                if tts:
                    tts.present = False
                    tts.interrupt("USER_DISCONNECTED")
                emit("user_left")

    @transport.event_handler("on_error")
    async def on_error(_transport, error):
        # Emit only a fixed vocabulary, never the SDK's potentially sensitive text.
        keywords = [
            word
            for word in (
                "token",
                "permission",
                "expired",
                "network",
                "connection",
                "camera",
                "microphone",
                "room",
                "certificate",
                "timeout",
                "auth",
                "proxy",
                "join",
                "invalid",
                "unsupported",
                "subscription",
                "ejected",
                "not found",
                "signaling",
                "socket",
                "server",
                "refused",
                "tls",
                "dns",
                "resolve",
                "closed",
                "reset",
                "websocket",
                "ssl",
                "handshake",
                "sfu",
            )
            if word in str(error).lower()
        ]
        error_type = (
            "DailyBillingRequired"
            if "account-missing-payment-method" in str(error)
            else "DailyTransportError"
        )
        emit("failed", error_type=error_type, sites=keywords)
        await worker.cancel()

    @transport.event_handler("on_left")
    async def on_left(_transport):
        emit("failed", error_type="DailyDisconnected")

    @transport.event_handler("on_call_state_updated")
    async def on_call_state_updated(_transport, state):
        if state in {"left", "error"}:
            emit("failed", error_type="DailyDisconnected")

    stopping = asyncio.Event()

    async def commands():
        # Keep reading persistence acknowledgements while a stop command drains the bot.
        while True:
            try:
                line = await reader.readline()
                if not line:
                    stopping.set()
                    return
                command = json.loads(line)
                if command.get("command") == "stop":
                    stopping.set()
                elif command.get("command") == "smoke_tone" and smoke_mode and participants:
                    await worker.queue_frame(OutputAudioRawFrame(tone(), 24000, 1))
                elif command.get("command") == "agent_status" and runtime:
                    if tts and command['generation'] > tts.minimum_generation:
                        tts.interrupt('SUPERSEDED', generation=command['generation'])
                    runtime.events.emit(command["type"], session_id=context.session_id,
                                        generation=command["generation"])
                elif command.get("command") == "agent_response" and runtime:
                    # Reuse UTF-8-safe Daily chunking; the browser validates the reassembled envelope.
                    response = command["response"]
                    runtime.events.emit("agent.response", session_id=context.session_id,
                        turn_id=response["id"], revision=response["revision"], generation=response["generation"],
                        text=json.dumps(response, ensure_ascii=False))
                    if response["code"] == "LOCATION_REQUIRED":
                        runtime.events.emit("location.required", session_id=context.session_id,
                                            generation=response["generation"], revision=response["revision"])
                    if tts:
                        tts.offer(response, speech_sequence=command.get('speech_sequence', 0),
                                  error=command.get('tts_error'))
                    emit("agent_ack", response_id=response["id"])
                elif command.get("command") == "turn_ack" and runtime:
                    if not tts or not tts.acknowledge(command['turn_id'], command['revision'], command['success']):
                        runtime.manager.acknowledge(command["turn_id"], command["revision"], command["success"])
            except (TimeoutError, ValueError, KeyError):
                stopping.set()
                return

    async def shutdown():
        await stopping.wait()
        if runtime:
            await runtime.close()
        await worker.cancel()

    monitor = asyncio.create_task(commands())
    stopper = asyncio.create_task(shutdown())
    try:
        await runner.run(worker)
    finally:
        if runtime:
            await runtime.close()
        for task in (monitor, stopper):
            task.cancel()
        await asyncio.gather(monitor, stopper, return_exceptions=True)


async def main():
    # Reserve the IPC fd and discard any incidental native/library stdout.
    output = os.fdopen(os.dup(sys.stdout.fileno()), "w", buffering=1)
    with open(os.devnull, "w") as sink:
        os.dup2(sink.fileno(), sys.stdout.fileno())

    def emit(kind, **fields):
        output.write(json.dumps({"event": kind, **fields}, ensure_ascii=False) + "\n")

    reader = asyncio.StreamReader(limit=262144)
    protocol = asyncio.StreamReaderProtocol(reader)
    await asyncio.get_running_loop().connect_read_pipe(lambda: protocol, sys.stdin)
    try:
        payload = json.loads(await asyncio.wait_for(reader.readline(), 10))
        await run_bot(payload, reader, emit)
    except Exception as error:
        # Static code locations aid diagnosis without exception messages or locals.
        sites = [
            f"{os.path.basename(frame.filename)}:{frame.lineno}"
            for frame in traceback.extract_tb(error.__traceback__)
        ]
        emit("failed", error_type=type(error).__name__, sites=sites)
    finally:
        output.close()


if __name__ == "__main__":
    asyncio.run(main())
