"""Exercise the actual Pipecat output queue and interruption behavior without Daily."""
import asyncio
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize('write_duration', [0, 0.02])
def test_output_pacing_accounts_for_time_spent_in_transport(monkeypatch, write_duration):
    pytest.importorskip('pipecat')
    from app.voice_worker import tts_output

    async def run():
        clock = 0.0
        sent_at = []
        async def sleep(delay):
            nonlocal clock
            clock += delay
        class Source:
            async def push_frame(self, frame):
                nonlocal clock
                sent_at.append(clock)
                clock += write_duration
                bridge.pending[1].set_result(None)
        monkeypatch.setattr(tts_output, 'monotonic', lambda: clock)
        monkeypatch.setattr(tts_output.asyncio, 'sleep', sleep)
        bridge = tts_output.TTSOutputBridge(Source())
        turn = SimpleNamespace(pcm=bytearray())
        for _ in range(10):
            await bridge.output(turn, b'\x01\x00' * 480)
        assert sent_at == pytest.approx([i * 0.02 for i in range(10)])
    asyncio.run(run())


@pytest.mark.parametrize("interrupt", [False, True])
def test_real_pipecat_output_records_only_written_audio(interrupt):
    pytest.importorskip('pipecat')
    from pipecat.pipeline.pipeline import Pipeline
    from pipecat.pipeline.worker import PipelineParams, PipelineWorker
    from pipecat.processors.frame_processor import FrameProcessor
    from pipecat.transports.base_output import BaseOutputTransport
    from pipecat.transports.base_transport import TransportParams
    from pipecat.workers.runner import WorkerRunner

    from app.voice_worker.tts_output import TTSOutputBridge

    async def run():
        started = asyncio.Event()
        writes = []
        writing = asyncio.Event()
        block = interrupt
        class Output(BaseOutputTransport):
            async def start(self, frame):
                await super().start(frame)
                await self.set_transport_ready(frame)
                started.set()
            async def write_audio_frame(self, frame):
                writing.set()
                if block:
                    await asyncio.Event().wait()
                writes.append(frame.audio)
                return True
        class Source(FrameProcessor):
            async def process_frame(self, frame, direction):
                await super().process_frame(frame, direction)
                await self.push_frame(frame, direction)
        source = Source()
        bridge = TTSOutputBridge(source)
        output = Output(TransportParams(audio_out_enabled=True, audio_out_sample_rate=24000,
                                        audio_out_10ms_chunks=2, audio_out_end_silence_secs=0))
        pipeline = Pipeline([source, output, bridge.observer])
        worker = PipelineWorker(pipeline, params=PipelineParams(audio_out_sample_rate=24000),
                                enable_rtvi=False, enable_turn_tracking=False, idle_timeout_secs=None)
        runner = WorkerRunner(handle_sigint=False)
        task = asyncio.create_task(runner.run(worker))
        try:
            await asyncio.wait_for(started.wait(), 3)
            first = SimpleNamespace(pcm=bytearray())
            sending = asyncio.create_task(bridge.output(first, b'\x01\x00' * 480))
            await asyncio.wait_for(writing.wait(), 3)
            if interrupt:
                sending.cancel()
                await asyncio.gather(sending, return_exceptions=True)
                assert not first.pcm
            else:
                await asyncio.wait_for(sending, 3)
                await asyncio.wait_for(bridge.output(first, b''), 3)
                assert bytes(first.pcm) == b'\x01\x00' * 480
            await bridge.flush()
            block = False
            second = SimpleNamespace(pcm=bytearray())
            await asyncio.wait_for(bridge.output(second, b'\x02\x00' * 480), 3)
            assert bytes(second.pcm) == b'\x02\x00' * 480
            assert len(writes) == (1 if interrupt else 2)
        finally:
            await worker.cancel()
            await asyncio.wait_for(task, 3)
    asyncio.run(run())
