"""Azure SDK callbacks bridge to a bounded async stream without blocking VAD."""
import asyncio
import threading
from xml.sax.saxutils import quoteattr

from app.integrations.tts import TTSError
from app.integrations.tts.pronunciation import spoken_markup


def ssml(config, text, language, code):
    style, rate = config.expression(language, code)
    body = f'<prosody rate="{rate:+d}%">{spoken_markup(text, language, code)}</prosody>'
    if style:
        body = f'<mstts:express-as style={quoteattr(style)} styledegree={quoteattr(config.style_degree(code))}>{body}</mstts:express-as>'
    return (f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
            f'xmlns:mstts="https://www.w3.org/2001/mstts" xml:lang="{language}-IN">'
            f'<voice name={quoteattr(config.voice(language))}>{body}</voice></speak>')


class AzureTTS:
    name = 'azure'

    def __init__(self, config):
        config.validate()
        self.config = config

    async def stream(self, text, language, code):
        import azure.cognitiveservices.speech as speechsdk
        config = self.config
        loop = asyncio.get_running_loop()
        chunks = asyncio.Queue(maxsize=256)
        closed = threading.Event()
        failure = []
        buffered = 0
        lock = threading.Lock()

        def offer(value):
            nonlocal buffered
            if closed.is_set():
                return
            size = len(value) if isinstance(value, bytes) else 0
            with lock:
                if buffered + size > 60 * 48000:
                    failure.append('TTS_BACKPRESSURE')
                    closed.set()
                    return
                buffered += size
            def deliver():
                if chunks.full():
                    failure.append('TTS_BACKPRESSURE')
                    closed.set()
                else:
                    chunks.put_nowait(value)
            try:
                loop.call_soon_threadsafe(deliver)
            except RuntimeError:
                closed.set()

        kwargs = {'subscription': config.key}
        kwargs['endpoint' if config.endpoint else 'region'] = config.endpoint or config.region
        sdk_config = speechsdk.SpeechConfig(**kwargs)
        sdk_config.set_speech_synthesis_output_format(speechsdk.SpeechSynthesisOutputFormat.Raw24Khz16BitMonoPcm)
        synth = speechsdk.SpeechSynthesizer(speech_config=sdk_config, audio_config=None)
        synth.synthesizing.connect(lambda e: offer(bytes(e.result.audio_data)) if e.result.audio_data else None)
        synth.synthesis_completed.connect(lambda e: offer(None))
        synth.synthesis_canceled.connect(lambda e: offer(TTSError()))
        # SDK futures are native blocking waits; only await them in a thread.
        operation = synth.speak_ssml_async(ssml(config, text, language, code))
        waiter = asyncio.create_task(asyncio.to_thread(operation.get))
        try:
            while True:
                if failure:
                    raise TTSError(failure[0])
                try:
                    value = await asyncio.wait_for(chunks.get(), config.timeout)
                except TimeoutError:
                    raise TTSError('TTS_TIMEOUT') from None
                if value is None:
                    break
                if isinstance(value, Exception):
                    raise value
                with lock:
                    buffered -= len(value)
                yield value
        finally:
            closed.set()
            try:
                await asyncio.wait_for(asyncio.to_thread(lambda: synth.stop_speaking_async().get()), 2)
            except (Exception, asyncio.CancelledError):
                pass
            waiter.cancel()
            await asyncio.gather(waiter, return_exceptions=True)
