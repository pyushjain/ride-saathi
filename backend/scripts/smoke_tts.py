"""Opt-in paid Azure synthesis check; synthetic phrases, no DB or R2 writes."""
import argparse
import asyncio
import json
import sys
import wave
from pathlib import Path
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import Settings  # noqa: E402
from app.integrations.tts.azure import AzureTTS  # noqa: E402
from app.voice_worker.encoding import encode_opus  # noqa: E402
from app.voice_worker.tts_config import TTSConfig  # noqa: E402


async def main(output_dir=None):
    settings = Settings()
    config = TTSConfig(settings.azure_speech_key, settings.azure_speech_region, settings.azure_speech_endpoint,
        settings.tts_timeout_seconds, settings.tts_voice_en, settings.tts_voice_hi, settings.tts_voice_te)
    provider = AzureTTS(config)
    from app.modules.agent.responses import render
    from app.modules.agent.schemas import Candidate
    place = Candidate(ref='sample', provider='ola', provider_place_id='sample', name='Ameerpet Metro Station',
        formatted_address='Ameerpet Metro Station, Hyderabad', latitude=17.4, longitude=78.4)
    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)
    for language in ('en', 'hi', 'te'):
        phrase = ' '.join([render('ASK_DESTINATION', language),
            render('CONFIRM_PLACE', language, selected=place), render('HANDOFF_READY', language)])
        code = 'CONFIRM_PLACE'
        began, first, pcm = monotonic(), None, bytearray()
        async with asyncio.timeout(30):
            async for chunk in provider.stream(phrase, language, code):
                if first is None:
                    first = round((monotonic() - began) * 1000)
                pcm.extend(chunk)
        if not pcm or len(pcm) % 2:
            raise ValueError('Invalid synthesis audio')
        if output_dir:
            with wave.open(str(output_dir / f'{language}-ride-saathi.wav'), 'wb') as audio:
                audio.setnchannels(1)
                audio.setsampwidth(2)
                audio.setframerate(24000)
                audio.writeframes(bytes(pcm))
            (output_dir / f'{language}-script.txt').write_text(phrase + '\n', encoding='utf-8')
        encoded = await encode_opus(bytes(pcm), 24000)
        print(json.dumps({'language': language, 'voice': config.voice(language), 'first_audio_ms': first,
                          'duration_ms': len(pcm) * 1000 // 48000, 'opus_bytes': len(encoded), 'passed': True}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', required=True, action='store_true')
    parser.add_argument("--output-dir", type=Path, help="Save synthetic WAV samples and scripts locally")
    args = parser.parse_args()
    try:
        asyncio.run(main(args.output_dir))
    except Exception as exc:
        print(json.dumps({'passed': False, 'error_type': type(exc).__name__, 'code': getattr(exc, 'code', None)}))
        raise SystemExit(1) from None
