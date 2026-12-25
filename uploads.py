"""Files that arrive in pieces, so a locked phone or a lost connection costs seconds instead of gigabytes."""
import hashlib
import os
import re
import shutil
import threading
import time
from typing import BinaryIO

import utils

PART_NAME = re.compile(r'airdrop-[0-9a-f]{32}\.part')
KEEP_PARTS_SECONDS = 2 * 24 * 3600
COPY_BYTES = 1024 * 1024


class WrongPlace(Exception):
    """The piece does not continue what is already here."""


def part_name(name: str, size: int, modified: str) -> str:
    """The same for the same file, so the phone can go on even after its page was closed."""
    return f'airdrop-{hashlib.sha256(f"{name}|{size}|{modified}".encode()).hexdigest()[:32]}.part'


def clear_old_parts(folder: str) -> None:
    """Remove the beginnings of files whose rest never came."""
    try:
        parts = [entry for entry in os.scandir(folder) if PART_NAME.fullmatch(entry.name)]
        for part in parts:
            if time.time() - part.stat().st_mtime > KEEP_PARTS_SECONDS:
                os.remove(part.path)
    except OSError:
        pass  # in use or gone already


class Uploads:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._finished: frozenset[str] = frozenset()

    def progress(self, folder: str, part: str) -> dict:
        """What is here. `finished` helps a phone that never heard the answer to its last piece."""
        with self._lock:
            path = os.path.join(folder, part)
            return {'received': os.path.getsize(path) if os.path.exists(path) else 0, 'finished': part in self._finished}

    def append(self, folder: str, part: str, name: str, size: int, offset: int, piece: BinaryIO) -> str | None:
        """Add a piece. Returns the path of the whole file with the last one, None before."""
        path = os.path.join(folder, part)
        with self._lock:
            if offset != (os.path.getsize(path) if os.path.exists(path) else 0):
                raise WrongPlace
            self._finished -= {part}
            with open(path, 'ab') as f:
                try:
                    shutil.copyfileobj(piece, f, COPY_BYTES)
                except BaseException:
                    f.truncate(offset)  # half a piece would shift everything after it
                    raise
            if os.path.getsize(path) < size:
                return None
            whole = os.path.join(folder, utils.avoid_duplicate_filename(folder, name))
            os.rename(path, whole)
            self._finished |= {part}
            return whole

    def forget(self, folder: str, part: str) -> None:
        with self._lock:
            path = os.path.join(folder, part)
            if os.path.exists(path):
                os.remove(path)
