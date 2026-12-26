"""Deepgram, the real speech-to-text engine. Nothing outside this file knows how it works.

One plain web request, so their SDK is not needed: it changed its calls between major versions.
"""

import json
import logging
from itertools import groupby
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import urllib3

from app.core.config import Settings
from app.integrations.asr.base import AsrResult, CannotTranscribe, Segment, Word

# Deepgram stops after 10 minutes and says so. A little longer, to hear that answer.
_ANSWER_SECONDS = 11 * 60
_CONNECT_SECONDS = 10

_UNAVAILABLE = "Transcription is not available right now. Please try again later."
_UNUSABLE = "We could not transcribe this recording."
_TOO_LONG = "This recording took too long to transcribe."

# Trying again by itself would not help with these. Everything else counts as temporary.
_PERMANENT = {
    400: _UNUSABLE,
    401: _UNAVAILABLE,  # wrong key
    402: _UNAVAILABLE,  # no credit left
    403: _UNAVAILABLE,  # the key may not use this model
    504: _TOO_LONG,
}

logger = logging.getLogger(__name__)


class DeepgramEngine:
    name = "deepgram"

    def __init__(self, settings: Settings, answer_seconds: float = _ANSWER_SECONDS) -> None:
        self._language = settings.deepgram_language
        options = {
            "model": settings.deepgram_model,
            "language": self._language,
            "smart_format": "true",
            "punctuate": "true",
            "diarize_model": "latest",  # who is speaking
            "utterances": "true",
            # Keeps recordings out of the training of their models (ADR 0005). Never remove this.
            "mip_opt_out": "true",
        }
        self._url = f"{settings.deepgram_url.rstrip('/')}/v1/listen?{urlencode(options)}"
        # A line break at the end would cause an error that quotes the whole key.
        self._key = settings.deepgram_api_key.get_secret_value().strip()
        # No retries here: the job queue does that, and counts them.
        self._http = urllib3.PoolManager(
            retries=False, timeout=urllib3.Timeout(connect=_CONNECT_SECONDS, read=answer_seconds)
        )

    def transcribe(self, audio: Path, seconds: float) -> AsrResult:
        headers = {
            "Authorization": f"Token {self._key}",
            "Content-Type": "audio/mp4",
            "Content-Length": str(audio.stat().st_size),
        }
        with audio.open("rb") as sound:
            try:
                answer = self._http.request("POST", self._url, body=sound, headers=headers)
            except urllib3.exceptions.ReadTimeoutError:
                if sound.tell() == 0:  # not even connected yet
                    raise
                # It may still be charged, so do not send it again without being asked.
                raise CannotTranscribe(_TOO_LONG) from None
        if answer.status != 200:
            _refuse(answer.status, answer.data)
        try:
            return _translate(json.loads(answer.data), self._language)
        except (ValueError, LookupError, TypeError, AttributeError):
            # Already charged, and the next answer would look the same. The cause could quote text.
            logger.error("Deepgram's answer has an unknown shape")
            raise CannotTranscribe(_UNUSABLE) from None


def _refuse(status: int, body: bytes) -> None:
    try:
        reason = json.loads(body).get("err_code")
    except (ValueError, AttributeError):
        reason = None
    context = {"context": {"status": status, "err_code": reason}}
    logger.error("Deepgram refused the request", extra=context)
    if status in _PERMANENT:
        raise CannotTranscribe(_PERMANENT[status])
    raise RuntimeError(f"Deepgram answered with status {status}")


def _translate(answer: dict[str, Any], language: str) -> AsrResult:
    logger.info(
        "Deepgram answered", extra={"context": {"deepgram_id": answer["metadata"]["request_id"]}}
    )
    numbers: dict[object, int] = {}  # their speaker to ours: 1, 2, 3 in the order they first speak
    segments: list[Segment] = []
    for utterance in answer["results"]["utterances"]:
        for speaker, group in groupby(utterance["words"], key=lambda word: word.get("speaker")):
            words = [_word(word) for word in group]
            segments.append(
                Segment(
                    speaker=numbers.setdefault(speaker, len(numbers) + 1),
                    text=" ".join(word.text for word in words),
                    start=words[0].start,
                    end=words[-1].end,
                    words=words,
                )
            )
    return AsrResult(language, segments, float(answer["metadata"]["duration"]))


def _word(word: dict[str, Any]) -> Word:
    text = word.get("punctuated_word") or word["word"]
    return Word(str(text), float(word["start"]), float(word["end"]))
