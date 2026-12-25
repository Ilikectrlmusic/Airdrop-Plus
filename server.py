import codecs
import ctypes
import hmac
import mimetypes
import os
import queue
import re
import shutil
import socket
import threading
import time
import traceback
import urllib.parse
import zlib
from pathlib import Path

import flask
from flask import Blueprint, Response, redirect, request, send_from_directory
from striprtf.striprtf import rtf_to_text
from waitress.channel import HTTPChannel
from waitress.parser import HTTPRequestParser, ParsingError
from waitress.server import create_server

from clipboard import ClipboardType, ClipboardUtil
from config import Config
from hub import Hub, is_image_name, thumbnail
from log import log
from notifier import INotifier
from result import Result
from uploads import Uploads, WrongPlace, part_name
import utils

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'web')
# Types the phone may render in the page. SVG and HTML stay downloads: they can carry scripts.
INLINE_IMAGE_TYPES = {'image/png', 'image/jpeg', 'image/gif', 'image/webp', 'image/bmp', 'image/heic', 'image/heif'}
LARGE_PREVIEW = 1280
# The first byte of a try with https, and the answer that this ends here (RFC 8446: fatal alert, handshake_failure).
HTTPS_HELLO, HTTPS_REFUSED = b'\x16', bytes([21, 3, 3, 0, 2, 2, 40])
KEEP_SECONDS = 365 * 24 * 3600
WEB_CSP = "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"


def key_matches(sent: str | None, key: str) -> bool:
    return hmac.compare_digest((sent or '').encode(), str(key).encode())


def web_build(device_id: str) -> str:
    """Another one as soon as anything a phone keeps changes: the files of the web app or the rules sent with them."""
    files = sorted(path for path in Path(WEB_DIR).rglob('*') if path.is_file())
    kept = [WEB_CSP.encode(), device_id.encode(), *(path.read_bytes() for path in files)]
    return f"{zlib.crc32(b''.join(kept)):08x}"


def address_towards(phone: str) -> str:
    """The address of this PC in the network of the phone. Picks the route only, nothing is sent."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
            route.connect((phone, 9))
            return route.getsockname()[0]
    except OSError:
        return utils.get_local_ipv4()


def mark_if_program(path: str) -> None:
    """Tell Windows that a received program came from another device, so it warns before running it."""
    extension = os.path.splitext(path)[1]
    if not extension or not ctypes.windll.shlwapi.AssocIsDangerous(ctypes.c_wchar_p(extension)):
        return
    try:
        with open(f'{path}:Zone.Identifier', 'w', encoding='ascii') as f:
            f.write('[ZoneTransfer]\nZoneId=3\n')
    except OSError:
        pass  # USB sticks formatted as FAT or exFAT cannot store the mark.


def device_name(user_agent: str) -> str:
    for token, name in (('iPhone', 'iPhone'), ('iPad', 'iPad'), ('Android', 'Android')):
        if token in user_agent:
            return name
    # The iOS Shortcut identifies itself as BackgroundShortcutRunner.
    return 'iPhone' if 'Shortcut' in user_agent else 'Phone'


def get_clipboard_dto(clipboard_type: ClipboardType, data: str):
    return {
        'type': clipboard_type.value,
        'data': data,
    }


SHORTCUT_PATH = '/shortcut'


def sent_key(path: str, header: str | None, query: str) -> str | None:
    """The key of a request. Only the Shortcut has it in the address, as that is the one thing it knows."""
    return dict(urllib.parse.parse_qsl(query)).get('k') if path == SHORTCUT_PATH else header


def _words(text: str, code: int = 200) -> tuple[flask.Response, int]:
    return flask.Response(text, mimetype='text/plain'), code


class Server:
    READ_AHEAD_BYTES = 64 * 1024
    STREAM_CHUNK_BYTES = 512 * 1024
    MAX_CLIPBOARD_UPLOAD_BYTES = 2 * 1024 * 1024
    MAX_NOTIFY_TEXT_LENGTH = 240
    # Waitress stops at 1 GB by default, which a few minutes of 4K video exceeds.
    MAX_UPLOAD_BYTES = 64 * 1024 ** 3
    MAX_BODY_WITHOUT_KEY = 1024 * 1024
    KEY_TOAST_SECONDS = 60.0
    SHORTCUT_PAUSE = 2.0
    MAX_NAME_LENGTH = 180
    CLIPBOARD_EXTENSIONS = {'.txt', '.text', '.rtf', '.htm', '.html'}

    def __init__(self, config: Config, notifier: INotifier, hub: Hub | None = None):
        self.config = config
        self.notifier = notifier
        self.hub = hub or Hub()
        self._last_key_toast = float('-inf')
        self.uploads = Uploads()
        self._build = web_build(config.device_id)
        # The files of the running transfer.
        # ponytail: one phone sends at a time. With two, one card can name files of both; a tuple per phone would fix it.
        self._arrived: tuple[dict, ...] = ()
        # Files from the Shortcut nobody was told about yet.
        self._shared: tuple[dict, ...] = ()
        self._shared_lock = threading.Lock()
        self._shared_timer = threading.Timer(0, self._tell_shared)

        self._notify_queue: queue.Queue = queue.Queue(maxsize=200)
        self._notify_thread = threading.Thread(
            target=self._notify_worker,
            name='AirDrop-Notifier',
            daemon=True,
        )
        self._notify_thread.start()

        self.blueprint = Blueprint('server', __name__)
        self.web = Blueprint('web', __name__)
        self.register_routes()
        self.register_web_routes()
        self.app = flask.Flask(__name__)
        self.app.register_blueprint(self.blueprint)
        self.app.register_blueprint(self.web)

    @staticmethod
    def _short_text(value, max_length: int) -> str:
        text = '' if value is None else str(value)
        text = text.replace('\r\n', '\n').strip()
        if text == '':
            return ''
        if len(text) <= max_length:
            return text
        return text[: max_length - 1] + '…'

    def _notify_worker(self):
        while True:
            callback, args, kwargs = self._notify_queue.get()
            try:
                callback(*args, **kwargs)
            except Exception:
                traceback.print_exc()
            finally:
                self._notify_queue.task_done()

    def _submit_notify(self, callback, *args, **kwargs):
        try:
            self._notify_queue.put_nowait((callback, args, kwargs))
        except queue.Full:
            # Skip low-priority notifications when queue is full to avoid blocking transfer requests.
            pass

    def _notify(self, title: str, msg: str):
        self._submit_notify(
            self.notifier.notify, self._short_text(title, 80), self._short_text(msg, self.MAX_NOTIFY_TEXT_LENGTH))

    def _show_future_files(self, folder: str | None, filename_list: list[str], to_mobile: bool):
        self._submit_notify(self.notifier.show_future_files, folder, filename_list, to_mobile)

    def _receive_text(self, text: str) -> tuple[bool, str]:
        """Put a text from the phone on the clipboard, in the list and on a notification."""
        success, msg = ClipboardUtil.set_text(text)
        if success:
            item = self.hub.add('in', 'text', '', text=text, size=len(text))
            self._submit_notify(self.notifier.show_received, (item,))
        else:
            self._notify('The text was not copied', msg)
        return success, msg

    def _list_file(self, path: str) -> dict:
        mark_if_program(path)
        name = os.path.basename(path)
        is_picture = is_image_name(name) and thumbnail(path)
        return self.hub.add('in', 'image' if is_picture else 'file', name, path=path, size=os.path.getsize(path))

    def _shared_file_arrived(self, path: str) -> None:
        """The Shortcut never says how many files come, so tell about all of them once it pauses."""
        item = self._list_file(path)
        with self._shared_lock:
            self._shared_timer.cancel()
            self._shared = (*self._shared, item)
            self._shared_timer = threading.Timer(self.SHORTCUT_PAUSE, self._tell_shared)
            self._shared_timer.daemon = True
            self._shared_timer.start()

    def _tell_shared(self) -> None:
        with self._shared_lock:
            items, self._shared = self._shared, ()
        if items:
            self._submit_notify(self.notifier.show_received, items)

    def _file_arrived(self, path: str, batch: int) -> None:
        """A whole file is here. With `batch`, tell about this many files, as it was the last one."""
        self._arrived = (*self._arrived, self._list_file(path))
        self.hub.step_incoming()
        if batch > 0:
            self._submit_notify(self.notifier.show_received, self._arrived[-batch:])

    def _take_upload(self, file, as_file: bool) -> tuple[str | None, str]:
        """Return the text an upload carries, or else the path it is saved under."""
        filename = self.sanitize_upload_filename(file.filename or '') or 'untitled.bin'
        head = file.stream.read(self.READ_AHEAD_BYTES)
        if not as_file and self.should_convert_upload_to_clipboard(filename, head):
            head += file.stream.read(max(0, self.MAX_CLIPBOARD_UPLOAD_BYTES - len(head)) + 1)
            if len(head) <= self.MAX_CLIPBOARD_UPLOAD_BYTES:
                text = self.extract_upload_text(filename, head)
                if text is not None:
                    return text, ''

        path = os.path.join(self.config.save_path, utils.avoid_duplicate_filename(self.config.save_path, filename))
        self._write_upload_stream(file.stream, path, head)
        return None, path

    def _write_upload_stream(self, file_stream, file_path: str, head_bytes: bytes):
        with open(file_path, 'wb') as f:
            if head_bytes:
                f.write(head_bytes)

            while True:
                chunk = file_stream.read(self.STREAM_CHUNK_BYTES)
                if not chunk:
                    break
                f.write(chunk)

    def listen(self, host: str, port: int):
        """Open the port and return the server to run(). Raises OSError when the port is taken."""
        server_config, hub, limit = self.config, self.hub, self.MAX_BODY_WITHOUT_KEY

        class Parser(HTTPRequestParser):
            def parse_header(self, header_plus):
                # Waitress stores the whole body on disk before the app sees the request,
                # so large uploads have to prove the key while only the headers are in.
                super().parse_header(header_plus)
                if key_matches(sent_key(self.path, self.headers.get('AUTHORIZATION'), self.query), server_config.key):
                    if self.path in ('/file/send', '/api/upload') and self.content_length:
                        hub.follow_upload(self.progress)
                elif self.chunked or self.content_length > limit:
                    raise ParsingError('Key mismatch')

            def progress(self) -> float:
                query = dict(urllib.parse.parse_qsl(self.query))  # a piece says where it belongs
                try:
                    before, size = int(query.get('offset', 0)), int(query.get('size', self.content_length))
                    return max(0.0, min(1.0, (before + self.body_bytes_received) / size))
                except (ValueError, ZeroDivisionError):
                    return 0.0

        class Channel(HTTPChannel):
            parser_class = Parser

            def received(self, data):
                # Safari tries https first and takes http once that fails. Waitress would go on waiting for a request,
                # and the phone shows an empty screen until it gives up after some seconds.
                if self.request is None and data.startswith(HTTPS_HELLO):
                    log.info('Refused https, so that the phone goes on with http')
                    self.send(HTTPS_REFUSED)
                    self.handle_close()
                    return False
                return super().received(data)

        server = create_server(
            self.app,
            host=host,
            port=port,
            threads=16,
            connection_limit=256,
            channel_timeout=45,
            cleanup_interval=15,
            ident='AirDrop',
            recv_bytes=256 * 1024,
            max_request_body_size=self.MAX_UPLOAD_BYTES,
        )
        server.channel_class = Channel
        return server

    @staticmethod
    def decode_text_bytes(raw: bytes) -> str | None:
        has_utf16_mark = raw.startswith((b'\xff\xfe', b'\xfe\xff'))
        for encoding in ('utf-16',) if has_utf16_mark else ('utf-8-sig', 'cp1252'):
            try:
                text = raw.decode(encoding)
            except UnicodeDecodeError:
                continue
            if '\x00' not in text:
                return text or None
        return None

    @staticmethod
    def is_probably_text_bytes(raw: bytes) -> bool:
        sample = raw[:4096]
        try:
            # Incremental: the cut may fall in the middle of a character.
            text = codecs.getincrementaldecoder('utf-8')().decode(sample)
        except UnicodeDecodeError:
            text = Server.decode_text_bytes(sample)
        if not text:
            return False
        return sum(ch < ' ' and ch not in '\n\r\t' for ch in text) <= len(text) // 100

    @staticmethod
    def rtf_to_plain_text(rtf_text: str) -> str:
        try:
            parsed = rtf_to_text(rtf_text).strip()
            if parsed != '':
                return parsed
        except Exception:
            pass

        def replace_hex(match):
            try:
                return bytes.fromhex(match.group(1)).decode('cp1252', errors='ignore')
            except Exception:
                return ''

        def replace_unicode(match):
            try:
                codepoint = int(match.group(1))
                if codepoint < 0:
                    codepoint += 65536
                return chr(codepoint)
            except Exception:
                return ''

        text = re.sub(r"\\'([0-9a-fA-F]{2})", replace_hex, rtf_text)
        text = re.sub(r'\\u(-?\d+)\??', replace_unicode, text)
        text = re.sub(r'\\par[d]? ?', '\n', text)
        text = re.sub(r'\\line ?', '\n', text)
        text = re.sub(r'\\tab ?', '\t', text)
        text = re.sub(r'\\[a-zA-Z]+-?\d* ?', '', text)
        text = text.replace(r'\\{', '{').replace(r'\\}', '}').replace(r'\\\\', '\\')
        text = text.replace('{', '').replace('}', '')
        text = text.replace('\r', '')
        text = re.sub(r'\n{3,}', '\n\n', text)
        return text.strip()

    def extract_upload_text(self, filename: str, raw: bytes):
        text = self.decode_text_bytes(raw)
        if text is None:
            return None
        stripped = text.strip('\ufeff').strip()
        if stripped == '':
            return None

        _, ext = os.path.splitext(filename.lower())
        if ext == '.rtf' or stripped.startswith('{\\rtf'):
            parsed = self.rtf_to_plain_text(stripped)
            return parsed if parsed != '' else None
        return stripped

    def should_convert_upload_to_clipboard(self, filename: str, head_bytes: bytes) -> bool:
        """Copied text arrives named like 'Text.txt' or with no extension. Every other type is a document."""
        extension = re.search(r'\.[a-z0-9]{1,10}$', filename.lower())
        if extension and extension.group() not in self.CLIPBOARD_EXTENSIONS:
            return False
        return self.is_probably_text_bytes(head_bytes)

    @staticmethod
    def sanitize_upload_filename(filename: str) -> str:
        # Also drops the marks that reverse text, which can make 'gpj.exe' read as 'exe.jpg'.
        candidate = re.sub(r'[\x00\u202a-\u202e\u2066-\u2069]', '', str(filename or ''))
        candidate = candidate.replace('\\', '/').split('/')[-1]
        candidate = candidate.strip()
        candidate = re.sub(r'[<>:\"/\\|?*\x00-\x1f]', '_', candidate)
        candidate = candidate.rstrip(' .')

        if candidate in ('', '.', '..'):
            return ''

        stem, extension = os.path.splitext(candidate)
        if len(candidate) > Server.MAX_NAME_LENGTH:
            extension = extension[:20]
            stem = stem[:Server.MAX_NAME_LENGTH - len(extension)].rstrip(' .')
            candidate = stem + extension
        reserved_names = {
            'CON', 'PRN', 'AUX', 'NUL',
            'COM1', 'COM2', 'COM3', 'COM4', 'COM5', 'COM6', 'COM7', 'COM8', 'COM9',
            'LPT1', 'LPT2', 'LPT3', 'LPT4', 'LPT5', 'LPT6', 'LPT7', 'LPT8', 'LPT9',
        }
        if stem.upper() in reserved_names:
            candidate = f'_{candidate}'

        return candidate

    @staticmethod
    def parse_version(value: str) -> tuple[int, ...] | None:
        value = str(value or '').strip()
        if len(value) > 64 or re.fullmatch(r'[0-9]+(?:\.[0-9]+){0,3}', value) is None:
            return None
        parts = [int(part) for part in value.split('.')]
        while len(parts) > 1 and parts[-1] == 0:
            parts.pop()
        return tuple(parts)

    def supports_shortcut(self, minimum_windows_version: str) -> bool:
        current = self.parse_version(self.config.version)
        minimum = self.parse_version(minimum_windows_version)
        return current is not None and minimum is not None and current >= minimum

    def register_routes(self):
        @self.blueprint.before_request
        def check_api_key():
            if request.path == '/device/info':
                return

            from_web_app = request.path.startswith('/api/')
            query = request.query_string.decode('ascii', 'replace')
            if not key_matches(sent_key(request.path, request.headers.get('Authorization'), query), self.config.key):
                # The web app shows its own pairing screen, so only the Shortcut needs a toast.
                if not from_web_app and time.monotonic() - self._last_key_toast > self.KEY_TOAST_SECONDS:
                    self._last_key_toast = time.monotonic()
                    self._notify('The iOS Shortcut has the wrong key', 'Set it up again from Connect phone.')
                if request.path == SHORTCUT_PATH:
                    return _words('This PC has a new key. Scan the code for the Shortcut on the PC again.', 401)
                return Result.error(msg='Key mismatch', code=401)

            self.hub.seen(device_name(request.headers.get('User-Agent', '')), checking_in=request.path == '/api/state')
            if from_web_app or request.path == SHORTCUT_PATH:
                return

            version = request.headers.get('ShortcutVersion')
            if version is None or version.strip() == '':
                return Result.error(msg='Missing ShortcutVersion', code=400)

            if not self.supports_shortcut(version):
                msg = f'Version mismatch\nWindows version: {self.config.version}\nMinimum Windows version required by shortcut: {version}'
                self._notify('The iOS Shortcut needs a newer AirDrop',
                             f'It works with version {version} or later. This is version {self.config.version}.')
                return Result.error(msg=msg, code=400)

        @self.blueprint.errorhandler(Exception)
        def handle_all_exceptions(error):
            traceback.print_exc()
            msg = str(error)
            self._notify('Something went wrong', msg)
            return Result.error(msg, 500)

        @self.blueprint.route('/device/info')
        def device_info():
            return Result.success(data={'device_id': self.config.device_id, 'version': self.config.version})

        @self.blueprint.route('/file/send/list', methods=['POST'])
        def send_file_list():
            filename_list = request.form['file_list'].splitlines()
            self.hub.begin_incoming(len(filename_list))
            self._arrived = ()
            self._show_future_files(self.config.save_path, filename_list, to_mobile=False)
            return Result.success(msg='Sent successfully')

        @self.blueprint.route('/file/send', methods=['POST'])
        def send_file():
            if 'file' not in request.files:
                return Result.error(msg='File is missing')

            notify_content = request.form.get('notify_content', '')
            # The Shortcut sends copied text as a file. The web app sends real files and says so.
            text, file_path = self._take_upload(request.files['file'], as_file=request.form.get('as_file') == '1')
            if text is not None:
                self.hub.step_incoming()
                success, msg = self._receive_text(text)
                return Result.success(msg='Sent successfully') if success else Result.error(msg=msg)
            # Never more than the phone names, in case it did not announce this transfer.
            self._file_arrived(file_path, batch=len(notify_content.splitlines()))
            return Result.success(msg='Sent successfully')

        @self.blueprint.route(SHORTCUT_PATH, methods=['POST'])
        def take_from_shortcut():
            """This address is all the Shortcut knows. It shows the words it gets back."""
            if 'file' not in request.files:
                return _words('Nothing arrived. Share a file, or copy something first.', 400)
            text, file_path = self._take_upload(request.files['file'], as_file=False)
            if text is None:
                self._shared_file_arrived(file_path)
                return _words(f'{os.path.basename(file_path)} is on {socket.gethostname()}')
            success, msg = self._receive_text(text)
            return _words(f'Text is on {socket.gethostname()}') if success else _words(msg, 500)

        @self.blueprint.route('/file/receive', methods=['POST'])
        def receive_file():
            path = (request.form.get('path') or '').strip()
            if path == '':
                return Result.error(msg='Missing path')
            # Only files the user copied on this PC, never an arbitrary path.
            if not os.path.isabs(path) or not self.hub.is_allowed(path):
                return Result.error(msg='This file was not shared', code=403)
            if not os.path.isfile(path):
                return Result.error(msg='File not found', code=404)

            file_name = os.path.basename(path)
            return flask.send_file(path, as_attachment=True, download_name=file_name)

        @self.blueprint.route('/clipboard/receive')
        def receive_clipboard():
            success, res = ClipboardUtil.get_text()
            if success:
                dto = get_clipboard_dto(ClipboardType.TEXT, res)
                self.hub.add('out', 'text', '', text=res, size=len(res), status='saved')
                self._notify('Text sent to your phone', res)
                return Result.success(data=dto)

            success, res = ClipboardUtil.get_files()
            if success:
                dto = get_clipboard_dto(ClipboardType.FILE, res)
                self.hub.allow_paths(res)
                file_names = [os.path.basename(path) for path in res]
                self._show_future_files(None, file_names, to_mobile=True)
                return Result.success(data=dto)

            success, res = ClipboardUtil.get_img_base64()
            if success:
                dto = get_clipboard_dto(ClipboardType.IMG, res)
                self._notify('Image sent to your phone', '')
                return Result.success(data=dto)

            msg = 'Windows clipboard is empty'
            self._notify('Nothing to send', 'Copy something on this PC first.')
            return Result.error(msg=msg)

        @self.blueprint.route('/clipboard/send', methods=['POST'])
        def send_clipboard():
            text = request.form.get('clipboard')
            if text is None and request.is_json:
                body = request.get_json(silent=True) or {}
                text = body.get('clipboard') or body.get('text')
            if text is None:
                raw_text = request.get_data(cache=False, as_text=True)
                if raw_text is not None and raw_text.strip() != '':
                    text = raw_text

            if text is None or text == '':
                msg = 'iPhone clipboard is empty'
                self._notify('Nothing to copy', 'The clipboard on your phone is empty.')
                return Result.error(msg=msg)

            success, msg = self._receive_text(str(text))
            return Result.success(msg='Sent successfully') if success else Result.error(msg=msg)

        @self.blueprint.route('/api/state')
        def api_state():
            opened = request.args.get('opened', '')
            if re.fullmatch(r'\d{1,8}(,\d{1,8}){6}', opened):
                log.info('The phone opened the page: drawn after %s ms, here after %s ms (name %s ms, %s bytes sent), '
                         'connected after %s ms (name %s ms), loaded again %s', *opened.split(','))
            rev, items = self.hub.items_for_phone()
            data = {
                'rev': str(rev), 'build': self._build,
                'hosts': [address_towards(request.remote_addr), f'{self.config.device_id}.local'],
            }
            if request.args.get('rev') == data['rev']:
                return Result.success(data=data)
            return Result.success(data={**data, 'pc': socket.gethostname(), 'items': items})

        @self.blueprint.route('/api/clipboard', methods=['POST'])
        def api_clipboard():
            if not self.hub.send_clipboard(ClipboardUtil):
                return Result.error(msg='Windows clipboard is empty', code=404)
            return Result.success()

        @self.blueprint.route('/api/upload', methods=['GET', 'PUT', 'DELETE'])
        def api_upload():
            name = self.sanitize_upload_filename(request.args.get('name', '')) or 'untitled.bin'
            size, offset = (request.args.get(key, type=int) for key in ('size', 'offset'))
            if size is None or size < 0:
                return Result.error(msg='Missing size', code=400)
            folder, part = self.config.save_path, part_name(name, size, request.args.get('modified', ''))
            if request.method == 'GET':
                return Result.success(data=self.uploads.progress(folder, part))
            if request.method == 'DELETE':
                self.uploads.forget(folder, part)
                return Result.success()

            if offset is None or offset < 0 or offset + (request.content_length or 0) > size:
                return Result.error(msg='Wrong size', code=400)
            if shutil.disk_usage(folder).free < size - offset:
                return Result.error(msg='Not enough space on the PC', code=507)
            try:
                path = self.uploads.append(folder, part, name, size, offset, request.stream)
            except WrongPlace:
                return Result.error(msg='Another piece is next', code=409)
            if path:
                self._file_arrived(path, batch=request.args.get('batch', 0, type=int))
            return Result.success()

        @self.blueprint.route('/api/upload/stopped', methods=['POST'])
        def api_upload_stopped():
            self.hub.stop_incoming()
            return Result.success()

        @self.blueprint.route('/api/items/<item_id>/saved', methods=['POST'])
        def api_saved(item_id: str):
            self.hub.set_status(item_id, 'saved')
            return Result.success()

    def _offered_file(self, item_id: str) -> dict:
        item = self.hub.get(item_id)
        if item is None or item['dir'] != 'out' or not os.path.isfile(item['path']):
            flask.abort(404)
        return item

    def register_web_routes(self):
        """The phone's web app. The page itself is public; everything it reads needs the key,
        except downloads, whose unguessable id is only ever listed to a paired phone."""

        @self.web.after_request
        def harden(response: Response):
            # The page checks whether the PC answers by its name too.
            response.headers['Content-Security-Policy'] = (
                f"{WEB_CSP}; connect-src 'self' http://{self.config.device_id}.local:*")
            response.headers['X-Content-Type-Options'] = 'nosniff'
            response.headers['Referrer-Policy'] = 'no-referrer'
            return response

        @self.web.route('/')
        def root():
            return redirect('/app')

        @self.web.route('/app')
        def app_page():
            """The phone keeps this page and its parts, so it opens without the PC and can say what to do.
            The page loads itself again when the PC answers with another build."""
            page = Path(WEB_DIR, 'mobile.html').read_text(encoding='utf-8')
            response = Response(page.replace('"/web/', f'"/web/{self._build}/'), mimetype='text/html')
            response.cache_control.max_age = KEEP_SECONDS
            return response

        @self.web.route('/web/<path:name>')
        def web_asset(name: str):
            keep = name.startswith(f'{self._build}/')
            return send_from_directory(WEB_DIR, re.sub(r'^[0-9a-f]{8}/', '', name), max_age=KEEP_SECONDS if keep else 0)

        @self.web.route('/dl/<item_id>')
        def download(item_id: str):
            item = self._offered_file(item_id)
            mime = mimetypes.guess_type(item['name'])[0] or 'application/octet-stream'
            inline = request.args.get('inline') == '1' and (mime in INLINE_IMAGE_TYPES or mime.startswith(('video/', 'audio/')))
            if not inline:
                self.hub.set_status(item_id, 'saved')
            return flask.send_file(item['path'], mimetype=mime, as_attachment=not inline, download_name=item['name'])

        @self.web.route('/get/<item_id>')
        def save_page(item_id: str):
            """Starts the download from a page of its own, for the web app on the home screen."""
            item = self._offered_file(item_id)
            with open(os.path.join(WEB_DIR, 'save.html'), encoding='utf-8') as page:
                return flask.render_template_string(
                    page.read(), id=item_id, name=item['name'], media=item['media'], preview=thumbnail(item['path']) is not None)

        @self.web.route('/dl/<item_id>/thumb')
        def download_thumb(item_id: str):
            size = {'size': LARGE_PREVIEW} if request.args.get('large') else {}
            data = thumbnail(self._offered_file(item_id)['path'], **size)
            if data is None:
                flask.abort(404)
            return Response(data, mimetype='image/jpeg')
