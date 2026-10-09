"""Pipecat boundary acknowledgements keep generated audio ahead by at most one chunk."""
import asyncio
from dataclasses import dataclass
from time import monotonic

from pipecat.frames.frames import DataFrame, OutputAudioRawFrame, TTSAudioRawFrame, TTSStoppedFrame
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor


@dataclass
class OutputBarrier(DataFrame):
    ready: object = None


class TTSOutputBridge:
    def __init__(self, source):
        self.source = source
        self.pending = None
        self.next_send = 0
        bridge = self

        class Observer(FrameProcessor):
            async def process_frame(self, frame, direction=FrameDirection.DOWNSTREAM):
                await super().process_frame(frame, direction)
                if direction == FrameDirection.DOWNSTREAM:
                    if isinstance(frame, OutputAudioRawFrame) and bridge.pending:
                        turn, ready = bridge.pending
                        # BaseOutputTransport forwards audio only after a successful write.
                        turn.pcm.extend(frame.audio)
                        if not ready.done():
                            ready.set_result(None)
                    elif isinstance(frame, OutputBarrier) and not frame.ready.done():
                        frame.ready.set_result(None)
                await self.push_frame(frame, direction)
        self.observer = Observer()

    async def flush(self):
        self.pending = None
        self.next_send = 0
        await self.source.broadcast_interruption()
        # This marker runs after the transport clears its media queue. A replacement
        # response waits for it before assigning audio to a new turn.
        ready = asyncio.get_running_loop().create_future()
        await self.source.push_frame(OutputBarrier(ready=ready))
        await asyncio.wait_for(ready, 2)

    async def output(self, turn, pcm):
        # A transport acceptance callback is not a playback acknowledgement. Pace
        # submissions ourselves so a fast native writer cannot buffer a whole reply.
        await asyncio.sleep(max(0, self.next_send - monotonic()))
        ready = asyncio.get_running_loop().create_future()
        if not pcm:
            await self.source.push_frame(TTSStoppedFrame())
            await self.source.push_frame(OutputBarrier(ready=ready))
            await ready
            return
        self.pending = (turn, ready)
        try:
            submitted = monotonic()
            await self.source.push_frame(TTSAudioRawFrame(pcm, 24000, 1))
            await ready
            # Daily's write callback already waits for the audio duration.
            # Only wait for time not spent writing; adding a full duration after
            # acknowledgement inserts silence between every 20ms audio frame.
            self.next_send = submitted + len(pcm) / 48000
        finally:
            if self.pending and self.pending[1] is ready:
                self.pending = None
