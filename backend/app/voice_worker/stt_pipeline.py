"""Wire the domain turn manager to Pipecat audio, VAD, and Daily events."""

import asyncio

from app.voice_worker.stt_config import STTConfig

METRICS = frozenset({
    "metadata_queue_depth", "audio_queue_depth", "client_events_dropped",
    "endpoint_to_final_ms", "stt_failures", "stt_fatal", "handoff_failures",
    "recordings_dropped", "audio_upload_retries", "audio_upload_failures", "audio_upload_ms",
})


class STTRuntime:
    def __init__(self, context, config, transport, emit):
        from pipecat.audio.vad.silero import SileroVADAnalyzer
        from pipecat.audio.vad.vad_analyzer import VADParams

        from app.integrations.audio_storage.r2 import R2AudioStore
        from app.integrations.speech.azure import AzureSpeechProvider
        from app.voice_worker.turn_events import ClientEvents
        from app.voice_worker.turn_manager import TurnManager

        config = STTConfig(**config)
        config.validate()
        self.transport, self.context, self.emit = transport, context, emit
        self.participants = set()
        self.manager = None
        self.events = ClientEvents(self.send, self.metric)
        self.storage = R2AudioStore(config.r2_endpoint, config.r2_bucket,
                                    config.r2_access_key, config.r2_secret_key)
        self.manager = TurnManager(
            context, AzureSpeechProvider(config.azure_key, config.azure_region), self.storage,
            self.events.emit, lambda snapshot: emit("turn_snapshot", snapshot=snapshot), self.metric,
        )
        self.vad = SileroVADAnalyzer(sample_rate=16000, params=VADParams(
            confidence=0.7, start_secs=0.2, stop_secs=config.endpoint_seconds, min_volume=0.6,
        ))
        self.vad.set_sample_rate(16000)
        self.closed = False
        self.close_task = None
        self.last_audio = asyncio.get_running_loop().time()
        self.watchdog = asyncio.create_task(self._watchdog())

    def metric(self, name, value):
        if name in METRICS:
            self.emit("turn_metric", name=name, value=value)
        if name == "stt_fatal":
            self.emit("failed", error_type="SpeechConfigurationError")

    async def send(self, message):
        from pipecat.transports.daily.transport import DailyOutputTransportMessageUrgentFrame

        for participant_id in tuple(self.participants):
            await self.transport.output().send_message(
                DailyOutputTransportMessageUrgentFrame(message=message, participant_id=participant_id)
            )

    async def audio(self, frame):
        from pipecat.audio.vad.vad_analyzer import VADState

        if self.closed or not self.participants:
            return
        if frame.sample_rate != 16000 or frame.num_channels != 1 or len(frame.audio) % 2:
            self.emit("failed", error_type="InvalidAudioFormat")
            return
        self.last_audio = asyncio.get_running_loop().time()
        # Analyze in audio order; STOPPING includes the endpoint silence in the same turn.
        state = await self.vad.analyze_audio(frame.audio)
        self.manager.feed(frame.audio, state in {VADState.SPEAKING, VADState.STOPPING})

    async def _watchdog(self):
        while True:
            await asyncio.sleep(0.25)
            if self.manager.active and asyncio.get_running_loop().time() - self.last_audio > 1:
                self.manager.disconnect()

    def disconnected(self):
        self.manager.disconnect()

    async def close(self):
        if self.close_task is None:
            self.closed = True
            self.close_task = asyncio.create_task(self._close())
        await asyncio.shield(self.close_task)

    async def _close(self):
        self.watchdog.cancel()
        await asyncio.gather(self.watchdog, return_exceptions=True)
        await self.manager.close()
        await self.events.close()
        await self.vad.cleanup()
        self.storage.close()
