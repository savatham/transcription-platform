"""Deepgram's documented answers, given by a local server. Never contacts the real one."""

import json
import logging
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Event, Thread
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.integrations.asr.base import AsrResult, CannotTranscribe, Segment, Word
from app.integrations.asr.deepgram import DeepgramEngine
from app.integrations.asr.factory import create_asr_engine

KEY = "secret-key"


def heard(text: str, start: float, end: float, speaker: int) -> dict[str, object]:
    plain = text.lower().strip(".,?!")
    return {"word": plain, "punctuated_word": text, "start": start, "end": end, "speaker": speaker}


# The second speaker starts in the middle of an utterance, and is not number 0 or 1.
ANSWER = {
    "metadata": {"request_id": "abc-123", "duration": 4.5},
    "results": {
        "utterances": [
            {"words": [heard("Hello,", 0.1, 0.5, 2), heard("Jane.", 0.5, 0.9, 2)]},
            {"words": [heard("Ready?", 1.5, 1.9, 2), heard("Yes!", 2.0, 2.3, 0)]},
        ]
    },
}


class Service(HTTPServer):
    """Stands in for Deepgram: gives a fixed answer and remembers the last request."""

    status, answer = 200, json.dumps(ANSWER).encode()
    path, headers, body = "", dict[str, str](), b""
    requests = 0
    location = ""
    may_answer = Event()


class Handler(BaseHTTPRequestHandler):
    server: Service

    def do_POST(self) -> None:
        service = self.server
        service.requests += 1
        service.path, service.headers = self.path, dict(self.headers)
        service.body = self.rfile.read(int(self.headers["Content-Length"]))
        service.may_answer.wait(5)
        self.send_response(service.status)
        if service.location:
            self.send_header("Location", service.location)
        self.end_headers()
        self.wfile.write(service.answer)

    def log_message(self, *_: object) -> None:
        pass


@pytest.fixture
def service() -> Iterator[Service]:
    server = Service(("127.0.0.1", 0), Handler)
    server.may_answer = Event()
    server.may_answer.set()
    Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    yield server
    server.may_answer.set()
    server.shutdown()
    server.server_close()


def transcribe(
    service: Service, folder: Path, answer_seconds: float = 5, key: str = KEY
) -> AsrResult:
    audio = folder / "audio.m4a"
    audio.write_bytes(b"sound" * 1000)
    settings = Settings().model_copy(
        update={
            "deepgram_api_key": SecretStr(key),
            "deepgram_url": f"http://127.0.0.1:{service.server_port}/",
            "deepgram_model": "nova-3",
            "deepgram_language": "en",
        }
    )
    return DeepgramEngine(settings, answer_seconds).transcribe(audio, 4.5)


def test_the_answer_becomes_segments_with_speakers_and_words(
    service: Service, tmp_path: Path
) -> None:
    result = transcribe(service, tmp_path)

    assert result == AsrResult(
        "en",
        [
            Segment(
                1, "Hello, Jane.", 0.1, 0.9, [Word("Hello,", 0.1, 0.5), Word("Jane.", 0.5, 0.9)]
            ),
            Segment(1, "Ready?", 1.5, 1.9, [Word("Ready?", 1.5, 1.9)]),
            Segment(2, "Yes!", 2.0, 2.3, [Word("Yes!", 2.0, 2.3)]),
        ],
        audio_seconds=4.5,
    )


def test_the_whole_recording_is_sent_and_kept_out_of_training(
    service: Service, tmp_path: Path
) -> None:
    transcribe(service, tmp_path)

    assert service.body == b"sound" * 1000
    assert service.headers["Authorization"] == f"Token {KEY}"
    assert service.headers["Content-Type"] == "audio/mp4"
    address = urlsplit(service.path)
    assert address.path == "/v1/listen"
    assert parse_qs(address.query) == {
        "model": ["nova-3"],
        "language": ["en"],
        "smart_format": ["true"],
        "punctuate": ["true"],
        "diarize_model": ["latest"],
        "utterances": ["true"],
        "mip_opt_out": ["true"],
    }


@pytest.mark.parametrize("name", ["fake", "deepgram"])
def test_the_setting_chooses_the_engine(name: str) -> None:
    update = {"asr_provider": name, "deepgram_api_key": SecretStr(KEY)}

    assert create_asr_engine(Settings().model_copy(update=update)).name == name


def test_a_recording_without_speech_has_no_segments(service: Service, tmp_path: Path) -> None:
    service.answer = json.dumps({**ANSWER, "results": {"utterances": []}}).encode()

    assert transcribe(service, tmp_path).segments == []


@pytest.mark.parametrize("status", [400, 401, 402, 403, 504])
def test_some_refusals_are_final(service: Service, tmp_path: Path, status: int) -> None:
    service.status, service.answer = status, b'{"err_code": "SOME_CODE", "err_msg": "Details"}'

    with pytest.raises(CannotTranscribe) as error:
        transcribe(service, tmp_path)

    assert "Details" not in str(error.value)
    assert service.requests == 1


@pytest.mark.parametrize("status", [408, 422, 429, 500, 502, 503])
def test_other_refusals_are_left_to_the_queue(
    service: Service, tmp_path: Path, status: int
) -> None:
    service.status, service.answer = status, b"not json"

    with pytest.raises(RuntimeError, match=str(status)):
        transcribe(service, tmp_path)

    assert service.requests == 1


def test_a_recording_is_not_sent_again_when_the_answer_takes_too_long(
    service: Service, tmp_path: Path
) -> None:
    service.may_answer.clear()

    with pytest.raises(CannotTranscribe, match="too long"):
        transcribe(service, tmp_path, answer_seconds=0.2)

    assert service.requests == 1


def test_the_key_is_not_passed_on_to_another_address(service: Service, tmp_path: Path) -> None:
    service.status, service.location = 302, "/elsewhere"

    with pytest.raises(RuntimeError, match="302"):
        transcribe(service, tmp_path)

    assert service.requests == 1


def test_a_line_break_after_the_key_does_no_harm(service: Service, tmp_path: Path) -> None:
    transcribe(service, tmp_path, key=f"{KEY}\n")

    assert service.headers["Authorization"] == f"Token {KEY}"


@pytest.mark.parametrize("results", [{}, {"utterances": [{"words": ["private words"]}]}])
def test_an_unknown_answer_is_not_paid_for_again(
    service: Service, tmp_path: Path, caplog: pytest.LogCaptureFixture, results: dict[str, object]
) -> None:
    service.answer = json.dumps({**ANSWER, "results": results, "said": "private words"}).encode()

    with caplog.at_level(logging.DEBUG), pytest.raises(CannotTranscribe):
        transcribe(service, tmp_path)

    assert "private" not in caplog.text


def test_neither_the_key_nor_the_text_is_logged(
    service: Service, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        transcribe(service, tmp_path)
        service.status = 401
        with pytest.raises(CannotTranscribe):
            transcribe(service, tmp_path)

    logged = caplog.text + str([record.__dict__ for record in caplog.records])
    assert KEY not in logged
    assert "Jane" not in logged
