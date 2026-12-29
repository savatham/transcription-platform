import os
import signal
import subprocess
import sys
import time

import pytest
from sqlalchemy.exc import ProgrammingError

from app.workers import main


def test_the_worker_knows_every_table_without_the_rest_of_the_app() -> None:
    # In a process of its own: here, other tests have already loaded the whole app.
    code = (
        "import app.workers.main; from app.db.base import Base; print(Base.metadata.sorted_tables)"
    )

    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)  # noqa: S603

    assert result.returncode == 0, result.stderr
    assert "users" in result.stdout


def test_a_stop_signal_is_not_lost_in_a_database_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Database libraries clean up when they are interrupted. If that fails, only their own error
    is left."""
    calls: list[str] = []

    def interrupted(*_: object) -> bool:
        calls.append("run")
        assert len(calls) == 1, "the worker went on"
        try:
            os.kill(os.getpid(), signal.SIGTERM)
            time.sleep(1)
        finally:
            raise ProgrammingError("ping", {}, Exception())

    monkeypatch.setattr(main, "run_next", interrupted)
    monkeypatch.setattr(main, "create_handlers", lambda *_: {})
    monkeypatch.setattr(main, "remove_leftovers", lambda: None)
    monkeypatch.setattr(main, "DATABASE_RETRY_SECONDS", 0)
    before = {number: signal.getsignal(number) for number in (signal.SIGTERM, signal.SIGINT)}
    try:
        main.main()
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)

    assert calls == ["run"]
