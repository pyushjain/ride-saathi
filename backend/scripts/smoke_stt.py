"""Opt-in paid Azure/R2 check using an explicitly supplied speech WAV.

Run: doppler run -- uv run --extra voice python scripts/smoke_stt.py speech.wav --language en
Requires 16 kHz mono PCM16, at most 60 seconds. Prints the full final transcript, not audio.
The uploaded synthetic test recording is deleted in finally; this does not touch user recordings.
"""

import argparse
import asyncio
import os
import sys
import wave
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.integrations.audio_storage.r2 import R2AudioStore  # noqa: E402
from app.integrations.speech.azure import AzureSpeechProvider  # noqa: E402
from app.voice_worker.encoding import encode_opus  # noqa: E402


async def run(path, language):
    with wave.open(str(path), "rb") as wav:
        if (
            wav.getframerate(),
            wav.getnchannels(),
            wav.getsampwidth(),
            wav.getcomptype(),
        ) != (16000, 1, 2, "NONE"):
            raise ValueError("Expected 16 kHz mono PCM16 WAV")
        if not 0 < wav.getnframes() <= 60 * 16000:
            raise ValueError("Expected 0–60 seconds of speech")
        pcm = wav.readframes(wav.getnframes())
    provider = AzureSpeechProvider(
        os.environ["AZURE_SPEECH_KEY"], os.environ["AZURE_SPEECH_REGION"]
    )
    store = R2AudioStore(
        os.environ["R2_ENDPOINT"],
        os.environ["R2_BUCKET"],
        os.environ["R2_ACCESS_KEY_ID"],
        os.environ["R2_SECRET_ACCESS_KEY"],
    )
    finals, turn_id = {}, uuid4()

    def collect(result):
        if result.final:
            finals.setdefault(result.result_id, result)

    stream = provider.create(
        turn_id,
        uuid4(),
        language,
        collect,
    )
    key = f"voice/{uuid4()}/{uuid4()}/user/{turn_id}.opus"
    attempted_upload = False
    try:
        await stream.start()
        for offset in range(0, len(pcm), 640):
            await stream.write_audio(pcm[offset : offset + 640])
            await asyncio.sleep(0.02)
        await asyncio.wait_for(stream.finish_input(), 5)
        # Azure finalizes phrases separately; assemble the whole recording in audio order.
        transcript = " ".join(
            result.text.strip()
            for result in sorted(finals.values(), key=lambda result: result.offset_ms)
            if result.text.strip()
        )
        if not transcript:
            raise RuntimeError("No speech recognized")
        print(f"\nFinal transcript ({language}):\n{transcript}\n", flush=True)
        opus = await encode_opus(pcm)
        attempted_upload = True
        await store.upload(key, opus)
        print("PASS: Azure final transcript received and Opus uploaded to R2.")
    finally:
        await stream.cancel()
        try:
            if attempted_upload:
                await store.delete(key)
                print("Synthetic smoke recording removed.")
        finally:
            store.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav", type=Path)
    parser.add_argument("--language", choices=("en", "hi", "te"), default="en")
    args = parser.parse_args()
    try:
        asyncio.run(run(args.wav, args.language))
    except Exception as error:
        print(
            f"FAIL: {type(error).__name__}; provider details suppressed.",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
