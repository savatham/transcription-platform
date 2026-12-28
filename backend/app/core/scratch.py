"""Temporary folders for files a worker is working on."""

from pathlib import Path
from shutil import rmtree
from tempfile import TemporaryDirectory, gettempdir

_PREFIX = "worker-files-"


def scratch_folder() -> TemporaryDirectory[str]:
    return TemporaryDirectory(prefix=_PREFIX)


def remove_leftovers() -> None:
    """Delete what a killed worker left on this machine. Call before starting work."""
    for folder in Path(gettempdir()).glob(f"{_PREFIX}*"):
        rmtree(folder, ignore_errors=True)
