"""Coordinate browser reads and file changes without waiting for slow HTTP clients."""

from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import BinaryIO, Iterator

_guard = Lock()
_readers: dict[Path, set[BinaryIO]] = {}
_changing: set[Path] = set()


@contextmanager
def preview_reader(path: Path) -> Iterator[BinaryIO]:
    key = path.resolve()
    with _guard:
        if key in _changing:
            raise FileNotFoundError(path)
        stream = path.open("rb")
        _readers.setdefault(key, set()).add(stream)
    try:
        yield stream
    finally:
        with _guard:
            stream.close()
            _readers[key].discard(stream)
            if not _readers[key]:
                del _readers[key]


@contextmanager
def changing_media(path: Path) -> Iterator[None]:
    """Release only this file's preview handles before a Windows move or unlink."""
    key = path.resolve()
    with _guard:
        if key in _changing:
            raise OSError("该文件正在处理中，请稍后重试")
        for stream in _readers.get(key, ()):
            stream.close()
        _changing.add(key)
    try:
        yield
    finally:
        with _guard:
            _changing.remove(key)
