"""Opt-in paid Azure synthesis check; synthetic phrases, no DB or R2 writes."""
import argparse
import asyncio
import json
import sys
from pathlib import Path
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import Settings  # noqa: E402
from app.integrations.tts.azure import AzureTTS  # noqa: E402
from app.voice_worker.encoding import encode_opus  # noqa: E402
from app.voice_worker.tts_config import TTSConfig  # noqa: E402


async def main():
    settings = Settings()
    config = TTSConfig(settings.azure_speech_key, settings.azure_speech_region, settings.azure_speech_endpoint,
        settings.tts_timeout_seconds, settings.tts_voice_en, settings.tts_voice_hi, settings.tts_voice_te)
    provider = AzureTTS(config)
    for language, phrase, code in [('en', 'Your destination is ready. Open Uber to continue.', 'HANDOFF_READY'),
        ('hi', 'वह जगह नहीं मिली। कृपया फिर कोशिश करें।', 'NO_PLACES'),
        ('te', 'మీరు ఎక్కడికి వెళ్లాలనుకుంటున్నారు?', 'ASK_DESTINATION')]:
        began, first, pcm = monotonic(), None, bytearray()
        async with asyncio.timeout(30):
            async for chunk in provider.stream(phrase, language, code):
                if first is None:
                    first = round((monotonic() - began) * 1000)
                pcm.extend(chunk)
        if not pcm or len(pcm) % 2:
            raise ValueError('Invalid synthesis audio')
        encoded = await encode_opus(bytes(pcm), 24000)
        print(json.dumps({'language': language, 'voice': config.voice(language), 'first_audio_ms': first,
                          'duration_ms': len(pcm) * 1000 // 48000, 'opus_bytes': len(encoded), 'passed': True}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', required=True, action='store_true')
    parser.parse_args()
    try:
        asyncio.run(main())
    except Exception as exc:
        print(json.dumps({'passed': False, 'error_type': type(exc).__name__, 'code': getattr(exc, 'code', None)}))
        raise SystemExit(1) from None
