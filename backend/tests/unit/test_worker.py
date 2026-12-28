import subprocess
import sys


def test_the_worker_knows_every_table_without_the_rest_of_the_app() -> None:
    # In a process of its own: here, other tests have already loaded the whole app.
    code = (
        "import app.workers.main; from app.db.base import Base; print(Base.metadata.sorted_tables)"
    )

    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)  # noqa: S603

    assert result.returncode == 0, result.stderr
    assert "users" in result.stdout
