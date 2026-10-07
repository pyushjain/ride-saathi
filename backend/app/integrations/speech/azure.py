"""One Azure continuous push stream per turn; SDK callbacks never own turn state."""

import asyncio
import json
import math
from contextlib import suppress

from app.integrations.speech import RecognitionEvent, SpeechError

LOCALES = {"en": "en-IN", "hi": "hi-IN", "te": "te-IN"}


class AzureSpeechProvider:
    name = "azure"

    def __init__(self, key, region):
        self.key, self.region = key, region

    def create(self, turn_id, generation, language, on_result):
        return AzureRecognition(self.key, self.region, turn_id, generation, language, on_result)


class AzureRecognition:
    def __init__(self, key, region, turn_id, generation, language, on_result):
        self.key, self.region = key, region
        self.turn_id, self.generation = turn_id, generation
        self.language, self.on_result = language, on_result
        self.loop = asyncio.get_running_loop()
        self.done = self.loop.create_future()
        self.recognizer = self.stream = None
        self.closed = False
        self.input_finished = False
        self.failure = None

    async def start(self):
        # Import lazily: transport-only API/worker installations do not need Azure.
        import azure.cognitiveservices.speech as sdk

        try:
            config = sdk.SpeechConfig(subscription=self.key, region=self.region)
            config.speech_recognition_language = LOCALES[self.language]
            config.output_format = sdk.OutputFormat.Detailed
            config.set_profanity(sdk.ProfanityOption.Raw)
            config.set_property(sdk.PropertyId.Speech_SegmentationSilenceTimeoutMs, "500")
            self.stream = sdk.audio.PushAudioInputStream(
                sdk.audio.AudioStreamFormat(samples_per_second=16000, bits_per_sample=16, channels=1)
            )
            self.recognizer = sdk.SpeechRecognizer(
                speech_config=config, audio_config=sdk.audio.AudioConfig(stream=self.stream)
            )
            self.recognizer.recognizing.connect(lambda e: self._result(e, False))
            self.recognizer.recognized.connect(lambda e: self._result(e, True))
            self.recognizer.session_stopped.connect(lambda e: self._schedule(self._complete))
            self.recognizer.canceled.connect(self._cancelled)
            await asyncio.wait_for(
                asyncio.to_thread(self.recognizer.start_continuous_recognition_async().get), 5
            )
            if self.failure:
                raise self.failure
        except Exception:
            raise self.failure or SpeechError() from None

    def _schedule(self, callback, *args):
        with suppress(RuntimeError):
            self.loop.call_soon_threadsafe(callback, *args)

    def _result(self, event, final):
        import azure.cognitiveservices.speech as sdk

        result = event.result
        expected = sdk.ResultReason.RecognizedSpeech if final else sdk.ResultReason.RecognizingSpeech
        if result.reason != expected or not result.text:
            return
        confidence = None
        if final:
            try:
                value = json.loads(result.json)["NBest"][0]["Confidence"]
                if isinstance(value, (int, float)) and math.isfinite(value) and 0 <= value <= 1:
                    confidence = float(value)
            except (ValueError, KeyError, IndexError, TypeError):
                pass
        frame = RecognitionEvent(
            self.turn_id, self.generation, result.result_id, result.text, final,
            int(result.offset / 10000), int(result.duration / 10000), confidence,
        )
        self._schedule(self._deliver, frame)

    def _deliver(self, frame):
        if not self.closed and not self.done.done():
            self.on_result(frame)

    def _cancelled(self, event):
        import azure.cognitiveservices.speech as sdk

        details = event.result.cancellation_details
        if details.reason == sdk.CancellationReason.EndOfStream:
            self._schedule(self._complete)
        elif details.reason == sdk.CancellationReason.Error:
            fatal = details.error_code in {
                sdk.CancellationErrorCode.AuthenticationFailure,
                sdk.CancellationErrorCode.BadRequest,
                sdk.CancellationErrorCode.Forbidden,
            }
            self._schedule(self._complete, SpeechError("STT_CONFIGURATION" if fatal else "STT_UNAVAILABLE", fatal=fatal))

    def _complete(self, error=None):
        if not self.done.done():
            self.failure = error
            self.done.set_result(None)

    async def write_audio(self, pcm):
        if self.done.done():
            raise self.failure or SpeechError()
        try:
            await asyncio.to_thread(self.stream.write, pcm)
        except Exception:
            raise SpeechError() from None

    async def finish_input(self):
        self.input_finished = True
        await asyncio.to_thread(self.stream.close)
        # EOS/session_stopped follows all phrase results; a phrase-final alone is insufficient.
        await asyncio.shield(self.done)
        if self.failure:
            raise self.failure

    async def cancel(self):
        self.closed = True
        if self.stream:
            with suppress(Exception):
                self.stream.close()
        if self.recognizer:
            with suppress(Exception, TimeoutError):
                await asyncio.wait_for(
                    asyncio.to_thread(self.recognizer.stop_continuous_recognition_async().get), 2
                )
        self.recognizer = self.stream = None
