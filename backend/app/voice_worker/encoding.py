"""Encode bounded PCM buffers without putting user audio on disk."""

import asyncio
import os


async def encode_opus(pcm, sample_rate=16000):
    process = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-f",
        "s16le",
        "-ar",
        str(sample_rate),
        "-ac",
        "1",
        "-i",
        "pipe:0",
        "-c:a",
        "libopus",
        "-b:a",
        "24k",
        "-application",
        "voip",
        "-f",
        "ogg",
        "pipe:1",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env={
            key: value for key, value in os.environ.items() if key in {"PATH", "LANG"}
        },
    )
    try:
        audio, _ = await asyncio.wait_for(process.communicate(pcm), 5)
        if process.returncode or not audio.startswith(b"OggS"):
            raise ValueError("Audio encoding failed")
        return audio
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
