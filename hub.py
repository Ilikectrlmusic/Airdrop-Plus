"""In-memory record of what moved between the PC and the phone.

The LAN server and the desktop window share one Hub. Items are never mutated:
every change replaces the item with a new dict and bumps `rev`.
"""
import base64
import functools
import io
import mimetypes
import os
import re
import secrets
import shutil
import tempfile
import threading
import time
import urllib.parse
from typing import Callable

from PIL import Image, ImageOps

from preview import windows_preview

MAX_ITEMS = 500
MAX_TEXT_CHARS = 200_000
ONLINE_SECONDS = 7.0
# A Shortcut says nothing between two files. The web app checks in every 2 seconds.
SHORTCUT_SILENCE_SECONDS = 120.0
WEB_APP_SILENCE_SECONDS = 15.0
# JPEG can be read at a reduced size, everything else has to be unpacked completely first.
MAX_FULL_DECODE_PIXELS = 50_000_000
THUMBNAIL_FORMATS = ('JPEG', 'PNG', 'GIF', 'WEBP', 'BMP')
CLIPBOARD_DIR = os.path.join(tempfile.gettempdir(), 'AirDrop')
IMAGE_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.heic', '.heif'}

# Windows may know other names for these, which Safari does not play, or none at all.
MEDIA_TYPES = {
    '.mov': 'video/quicktime', '.mp4': 'video/mp4', '.m4v': 'video/mp4', '.mkv': 'video/x-matroska',
    '.mp3': 'audio/mpeg', '.m4a': 'audio/mp4', '.aac': 'audio/aac', '.wav': 'audio/wav', '.flac': 'audio/flac',
    '.heic': 'image/heic', '.heif': 'image/heif', '.webp': 'image/webp',
}
for _extension, _type in MEDIA_TYPES.items():
    mimetypes.add_type(_type, _extension)

# Without the characters no address may contain, so nothing can slip into the browser's command line.
WEB_LINK = re.compile(r'(?<![A-Za-z0-9_@.])(?:https?://|www\.(?=\w))[^\s"<>\\^`{|}]+', re.IGNORECASE)


def is_image_name(name: str) -> bool:
    return os.path.splitext(name)[1].lower() in IMAGE_EXTENSIONS


def media_of(name: str) -> str:
    """'image', 'video', 'audio' or 'document' for files worth a look inside, '' for all others."""
    mime = mimetypes.guess_type(name)[0] or ''
    if mime == 'application/pdf':
        return 'document'
    major = mime.split('/')[0]
    return major if major in ('image', 'video', 'audio') else ''


def find_link(text: str) -> tuple[str, bool]:
    """The first web address in a text, and whether the text is nothing else. ('', False) without one."""
    text = text.strip()
    match = WEB_LINK.search(text)
    if not match:
        return '', False
    found = match.group()
    if found != text:
        # The end of the sentence is not part of the address. A bracket is, when it was opened there.
        found = found.rstrip('.,;:!?\'*_~')
        if found.endswith(')') and '(' not in found:
            found = found.rstrip(').,;:!?')
    link = found if found.lower().startswith('http') else f'https://{found}'
    try:
        parts = urllib.parse.urlsplit(link)
        host = parts.port != 0 and parts.hostname  # asking for the port checks it
    except ValueError:
        return '', False
    return (link, found == text) if host else ('', False)


def _read_image(path: str, size: int) -> Image.Image | None:
    try:
        with Image.open(path, formats=THUMBNAIL_FORMATS) as img:
            if img.format not in ('JPEG', 'MPO') and img.width * img.height > MAX_FULL_DECODE_PIXELS:
                return None
            img.draft('RGB', (size * 2, size * 2))
            thumb = ImageOps.exif_transpose(img)
            thumb.thumbnail((size, size))
            return thumb.convert('RGB')
    except Exception:
        return None  # HEIC, corrupt or oversized


@functools.lru_cache(maxsize=128)
def _thumbnail(path: str, _mtime: float, size: int) -> bytes | None:
    thumb = (_read_image(path, size) if is_image_name(path) else None) or windows_preview(path, size)
    if thumb is None:
        return None
    out = io.BytesIO()
    thumb.save(out, format='JPEG', quality=82)
    return out.getvalue()


def thumbnail(path: str, size: int = 160) -> bytes | None:
    """A small JPEG of a photo, video, song cover or PDF. None when there is nothing to show."""
    # Only for these: Windows follows what is inside a shortcut file, for example.
    if not path or not media_of(path):
        return None
    try:
        return _thumbnail(path, os.path.getmtime(path), size)
    except OSError:
        return None


def clear_clipboard_images() -> None:
    """Remove copied images left over from earlier runs."""
    shutil.rmtree(CLIPBOARD_DIR, ignore_errors=True)


def _path_key(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


class Hub:
    def __init__(self):
        self._lock = threading.RLock()
        self._items: tuple[dict, ...] = ()
        self._offered: frozenset[str] = frozenset()
        self._phone: dict | None = None
        self._incoming: dict | None = None
        self._upload: Callable[[], float] | None = None
        # Starts from the clock so a phone never mistakes a restarted server for "nothing changed".
        self.rev = int(time.time() * 1000)

    # ---- items ---------------------------------------------------------

    def add(self, direction: str, kind: str, name: str, *, path: str = '', text: str = '',
            size: int = 0, status: str = 'done') -> dict:
        link, only_link = find_link(text) if kind == 'text' else ('', False)
        item = {
            # Doubles as the capability in the phone's download URL, so keep it unguessable.
            'id': secrets.token_urlsafe(16),
            'dir': direction,
            'kind': kind,
            'media': media_of(name) if kind != 'text' else '',
            'name': name,
            'path': path,
            'text': text[:MAX_TEXT_CHARS],
            'link': link,
            'only_link': only_link,
            'size': size,
            'status': status,
            'ts': time.time(),
        }
        with self._lock:
            self._items = (item, *self._items)[:MAX_ITEMS]
            self.rev += 1
        return item

    def get(self, item_id: str) -> dict | None:
        return next((i for i in self._items if i['id'] == item_id), None)

    def set_status(self, item_id: str, status: str) -> None:
        with self._lock:
            if not any(i['id'] == item_id and i['status'] != status for i in self._items):
                return
            self._items = tuple({**i, 'status': status} if i['id'] == item_id else i for i in self._items)
            self.rev += 1

    def remove(self, item_id: str) -> None:
        with self._lock:
            self._items = tuple(i for i in self._items if i['id'] != item_id)
            self.rev += 1

    def clear(self) -> None:
        with self._lock:
            self._items = ()
            self.rev += 1

    # ---- PC -> phone ---------------------------------------------------

    def send_files(self, paths: list[str]) -> tuple[int, int]:
        """Offer files to the phone. Returns (sent, skipped); folders are skipped."""
        files = [os.path.abspath(p) for p in paths if p and os.path.isfile(p)]
        for path in files:
            kind = 'image' if is_image_name(path) else 'file'
            self.add('out', kind, os.path.basename(path), path=path,
                     size=os.path.getsize(path), status='waiting')
        return len(files), len(paths) - len(files)

    def send_clipboard(self, clipboard) -> bool:
        """Offer whatever is on the Windows clipboard. False when it is empty."""
        ok, text = clipboard.get_text()
        if ok and text:
            self.add('out', 'text', '', text=text, size=len(text), status='waiting')
            return True

        ok, files = clipboard.get_files()
        if ok and files:
            return self.send_files(files)[0] > 0

        ok, encoded = clipboard.get_img_base64()
        if not ok:
            return False
        os.makedirs(CLIPBOARD_DIR, exist_ok=True)
        # A folder each, so two images copied within a second keep their own file.
        path = os.path.join(tempfile.mkdtemp(dir=CLIPBOARD_DIR), time.strftime('Clipboard %Y-%m-%d %H-%M-%S.png'))
        with open(path, 'wb') as f:
            f.write(base64.b64decode(encoded))
        return self.send_files([path])[0] > 0

    def items_for_phone(self) -> tuple[int, list[dict]]:
        """List offered items with the revision they belong to. Listing them is what makes them 'arrived'."""
        with self._lock:
            if any(i['dir'] == 'out' and i['status'] == 'waiting' for i in self._items):
                self._items = tuple(
                    {**i, 'status': 'arrived'} if i['dir'] == 'out' and i['status'] == 'waiting' else i
                    for i in self._items
                )
                self.rev += 1
            return self.rev, [{k: v for k, v in i.items() if k != 'path'} for i in self._items if i['dir'] == 'out']

    def revoke(self) -> None:
        """Take back everything offered, for when the key changes."""
        with self._lock:
            self._items = tuple(i for i in self._items if i['dir'] != 'out')
            self._offered = frozenset()
            self.rev += 1

    # ---- iOS Shortcut file access -------------------------------------

    def allow_paths(self, paths: list[str]) -> None:
        """Remember the paths the last clipboard read handed out."""
        self._offered = frozenset(_path_key(p) for p in paths)

    def is_allowed(self, path: str) -> bool:
        return _path_key(path) in self._offered

    # ---- phone -> PC progress -----------------------------------------

    def follow_upload(self, progress: Callable[[], float]) -> None:
        """A file starts to arrive. `progress` tells how much of it is here, from 0 to 1."""
        self._upload = progress

    def begin_incoming(self, total: int) -> None:
        with self._lock:
            now = time.monotonic()
            self._incoming = {'total': total, 'done': 0, 'part': 0.0, 'at': now, 'moved': now}
            self._upload = None
            self.rev += 1

    def stop_incoming(self) -> None:
        with self._lock:
            self._incoming = self._upload = None
            self.rev += 1

    def step_incoming(self) -> None:
        with self._lock:
            self._upload = None
            if self._incoming is None:
                return
            done = self._incoming['done'] + 1
            finished = done >= self._incoming['total']
            self._incoming = None if finished else {**self._incoming, 'done': done, 'at': time.monotonic()}
            self.rev += 1

    # ---- presence ------------------------------------------------------

    def seen(self, name: str, checking_in: bool = False) -> None:
        now = time.monotonic()
        checked_in = now if checking_in else (self._phone or {}).get('checked_in', float('-inf'))
        self._phone = {'name': name, 'at': now, 'ts': time.time(), 'checked_in': checked_in}

    def _still_incoming(self, now: float) -> bool:
        started, phone = self._incoming['at'], self._phone or {}
        from_web_app = phone.get('checked_in', float('-inf')) >= started
        patience = WEB_APP_SILENCE_SECONDS if from_web_app else SHORTCUT_SILENCE_SECONDS
        return now - max(started, self._incoming['moved'], phone.get('at', started)) < patience

    def snapshot(self) -> dict:
        now = time.monotonic()
        with self._lock:
            part = self._upload() if self._upload else 0.0
            if self._incoming and part != self._incoming['part']:
                self._incoming = {**self._incoming, 'part': part, 'moved': now}
            if self._incoming and not self._still_incoming(now):
                self._incoming = self._upload = None
            incoming, phone = self._incoming, self._phone
            return {
                'rev': self.rev,
                'items': list(self._items),
                'incoming': incoming and {name: incoming[name] for name in ('total', 'done', 'part')},
                'phone': phone and {
                    'name': phone['name'],
                    'online': incoming is not None or now - phone['at'] < ONLINE_SECONDS,
                    'ts': phone['ts'],
                },
            }
