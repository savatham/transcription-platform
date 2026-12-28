"""Steps of an upload, the way a browser takes them."""

import urllib.request
from urllib.error import HTTPError

from fastapi.testclient import TestClient
from httpx2 import Response


def start(browser: TestClient, filename: str = "talk.mp3", size: int = 100) -> Response:
    body = {"filename": filename, "size_bytes": size}
    return browser.post("/api/v1/files", json=body)


def send(started: Response, content: bytes, without: str = "") -> int:
    """Upload the way a browser does and return the storage's status code."""
    answer = started.json()
    headers = {k: v for k, v in answer["upload_headers"].items() if k != without}
    request = urllib.request.Request(  # noqa: S310
        answer["upload_url"], data=content, headers=headers, method="PUT"
    )
    try:
        with urllib.request.urlopen(request) as reply:  # noqa: S310
            return int(reply.status)
    except HTTPError as error:
        return error.code


def finish(browser: TestClient, started: Response) -> Response:
    return browser.post(f"/api/v1/files/{started.json()['id']}/finish")
