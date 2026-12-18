"""Validate and normalize client recordings before dispatch to speech providers."""
from __future__ import annotations

import base64
import binascii
import io
import os
import subprocess
import wave
from threading import BoundedSemaphore

from fastapi import HTTPException

SAMPLE_RATE = 16_000
FORMATS = {"audio/webm": "matroska", "audio/ogg": "ogg", "audio/mp4": "mov", "audio/mpeg": "mp3", "audio/wav": "wav"}
DECODERS = BoundedSemaphore(4)


def _pcm_wav(audio: bytes) -> tuple[bytes, float] | None:
    try:
        with wave.open(io.BytesIO(audio)) as stream:
            if (stream.getnchannels(), stream.getsampwidth(), stream.getframerate()) != (1, 2, SAMPLE_RATE):
                return None
            count = stream.getnframes()
            pcm = stream.readframes(count)
    except (ValueError, EOFError, wave.Error):
        return None
    if len(pcm) != count * 2:
        raise HTTPException(422, "invalid audio")
    return pcm, count / SAMPLE_RATE


def _decode_recording(audio: bytes, mime: str, max_seconds: int) -> tuple[bytes, float]:
    # The cache protocol provides seeks for MP4. The production container mounts /tmp as memory.
    if not DECODERS.acquire(blocking=False):
        raise HTTPException(429, "audio decoder busy")
    try:
        result = subprocess.run(  # noqa: S603 - trusted executable and fixed arguments, client data is stdin
            [os.environ.get("FFMPEG_BINARY", "ffmpeg"), "-nostdin", "-hide_banner", "-loglevel", "error", "-xerror",
             "-max_alloc", "33554432", "-threads", "1", "-protocol_whitelist", "cache,pipe",
             "-f", FORMATS[mime], "-i", "cache:pipe:0", "-map", "0:a:0",
             "-t", str(max_seconds + 1), "-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1"],
            input=audio, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=6, check=True,
        )
    except FileNotFoundError:
        raise HTTPException(503, "audio decoder unavailable") from None
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
        raise HTTPException(422, "invalid or unsupported audio") from None
    finally:
        DECODERS.release()
    return result.stdout, len(result.stdout) / (2 * SAMPLE_RATE)


def prepare_audio(encoded: str | None, mime: str, max_seconds: int) -> tuple[bytes | None, float]:
    if not encoded:
        return None, 0
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, "invalid audio_b64") from None
    parsed = _pcm_wav(raw) if mime == "audio/wav" else None
    pcm, seconds = parsed if parsed is not None else _decode_recording(raw, mime, max_seconds)
    if not pcm or seconds > max_seconds:
        raise HTTPException(422, "audio duration out of range")
    output = io.BytesIO()
    with wave.open(output, "wb") as stream:
        stream.setparams((1, 2, SAMPLE_RATE, 0, "NONE", ""))
        stream.writeframes(pcm)
    return output.getvalue(), seconds
