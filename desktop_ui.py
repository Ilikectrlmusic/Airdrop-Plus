"""The desktop window: web UI in a native shell.

JavaScript talks to `Api` over the in-process bridge, never over HTTP, so
settings and local file actions are not reachable from the network.
"""
import base64
import json
import logging
import mimetypes
import os
import socket
import subprocess
import sys
import threading
import urllib.parse
import webbrowser
from typing import Callable

import flask
import segno
import webview
import win32con
import win32gui
from PIL import Image
from pystray import Icon, Menu, MenuItem
from webview.dom import DOMEventHandler

from clipboard import ClipboardUtil
from config import DEFAULT_KEY, Config
from firewall import ensure_network_permission
from hub import Hub, thumbnail
from startup import set_startup_enabled
from utils import show_in_folder
from window_frame import remove_title_bar, restore_title_bar

WINDOW_TITLE = 'AirDrop'
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(BASE_DIR, 'web')
STATIC_DIR = os.path.join(BASE_DIR, 'static')

GITHUB_URL = 'https://github.com/vinitgirdhar/Airdrop'
# pywebview evaluates its bridge calls with eval(), so that has to stay allowed.
DESKTOP_CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-eval'; "
    "img-src 'self' data:; style-src 'self' 'unsafe-inline'"
)
# Opened with their default app on click. Anything else is only shown in Explorer,
# so a program received from the phone never runs from this window.
OPENABLE_PREFIXES = ('image/', 'video/', 'audio/')
# These count as audio or video too, but make the player fetch whatever addresses they contain.
PLAYLISTS = ('.m3u', '.m3u8', '.pls', '.asx', '.wax', '.wvx', '.wmx')
WINDOW_BG = {'light': '#F3F5F7', 'dark': '#101317'}


def _qr(text: str) -> list[str]:
    return [''.join('1' if cell else '0' for cell in row) for row in segno.make(text, error='m', micro=False).matrix]


def is_openable(path: str) -> bool:
    if path.lower().endswith(PLAYLISTS):
        return False
    mime = mimetypes.guess_type(path)[0] or ''
    return mime == 'application/pdf' or (mime.startswith(OPENABLE_PREFIXES) and mime != 'image/svg+xml')


def set_page_theme(theme: str) -> None:
    """Show both windows in this theme. Their pages see it as the one of Windows, so no style has to know about it."""
    from System import Action

    # WebView2's own PreferredColorScheme does nothing in private mode, which pywebview runs in.
    features = [{'name': 'prefers-color-scheme', 'value': '' if theme == 'system' else theme}]

    def paint(form) -> None:
        # pywebview paints the frame again on every change in Windows' settings, and asks this first.
        form.is_dark_theme = type(form).is_dark_theme.__get__(form) if theme == 'system' else lambda: theme == 'dark'
        if not form.pywebview_window.frameless:
            form.update_title_bar_theme()
        browser = form.browser.webview.CoreWebView2
        if browser:
            browser.CallDevToolsProtocolMethodAsync('Emulation.setEmulatedMedia', json.dumps({'features': features}))

    for window in webview.windows:
        if window.native:
            window.native.Invoke(Action(lambda form=window.native: paint(form)))


def theme_from_the_start(window: webview.Window, api: 'Api') -> None:
    """The browser in the window starts a moment later. Its page then opens in the chosen theme right away."""
    window.native.browser.webview.CoreWebView2InitializationCompleted += lambda *_: set_page_theme(api._config.theme)


def asset_server(page: str) -> flask.Flask:
    app = flask.Flask('airdrop_desktop', static_folder=None)

    @app.after_request
    def harden(response):
        response.headers['Content-Security-Policy'] = DESKTOP_CSP
        response.headers['Cache-Control'] = 'no-store'
        return response

    app.add_url_rule('/', 'index', lambda: flask.send_from_directory(WEB_DIR, page))
    app.add_url_rule('/web/<path:name>', 'web', lambda name: flask.send_from_directory(WEB_DIR, name))
    app.add_url_rule('/static/<path:name>', 'static', lambda name: flask.send_from_directory(STATIC_DIR, name))
    return app


def restart_application(entry_script: str):
    command = [sys.executable] if getattr(sys, 'frozen', False) else [sys.executable, entry_script]
    flags = 0
    if os.name == 'nt':
        flags = (subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
                 | subprocess.CREATE_BREAKAWAY_FROM_JOB)
    subprocess.Popen(
        command,
        cwd=os.path.dirname(entry_script),
        env={**os.environ, 'AIRDROP_RESTART_PARENT_PID': str(os.getpid())},
        creationflags=flags,
    )
    os._exit(0)


class Api:
    """Everything public here is callable from the window's JavaScript."""

    def __init__(self, config: Config, hub: Hub, entry_script: str, network: Callable[[], dict]):
        self._config = config
        self._hub = hub
        self._entry_script = entry_script
        self._network = network
        self._window: webview.Window | None = None
        self._skipped = 0
        self._first_run = config.is_first_run

    # ---- reading -------------------------------------------------------

    def boot(self) -> dict:
        return {
            'pc': socket.gethostname(),
            'version': self._config.version,
            'first_run': self._first_run,
            'default_save_path': os.path.join(os.path.expanduser('~'), 'Downloads'),
            'settings': self._settings(),
        }

    def state(self, rev: int = 0) -> dict:
        snap = self._hub.snapshot()
        phone = snap['phone']
        if phone and phone['online']:
            self._config.remember_phone(phone['name'])
        skipped, self._skipped = self._skipped, 0
        result = {
            **snap,
            'phone': phone or (self._config.phone_name and {'name': self._config.phone_name, 'online': False, 'ts': 0}),
            'network': self._network(),
            'skipped': skipped,
        }
        if rev == snap['rev']:
            del result['items']
        return result

    def _page(self, use_ip: bool) -> str:
        """Address of the phone page. The key sits in the fragment, which browsers never put in a request."""
        network = self._network()
        host = network['ip'] if use_ip else f'{self._config.device_id}.local'
        # The port in use now. A changed one in Settings only starts working after a restart.
        return f"http://{host}:{network['port']}/app#k={urllib.parse.quote(self._config.key, safe='')}"

    def pairing(self, use_ip: bool = False) -> dict:
        page = self._page(use_ip)
        return {'address': page.partition('#')[0], 'qr': _qr(page)}

    def shortcut(self, use_ip: bool = False) -> dict:
        """The same page, but it opens with the steps for the iOS Shortcut."""
        return {'qr': _qr(f'{self._page(use_ip)}&shortcut')}

    def thumb(self, item_id: str) -> str | None:
        item = self._hub.get(item_id)
        data = item and thumbnail(item['path'])
        return data and 'data:image/jpeg;base64,' + base64.b64encode(data).decode()

    def _settings(self) -> dict:
        cfg = self._config
        return {
            'key': cfg.key,
            'weak_key': cfg.key == DEFAULT_KEY,
            'port': cfg.port,
            'device_id': cfg.device_id,
            'save_path': cfg.save_path,
            'auto_start': cfg.auto_start,
            'startup_notify': cfg.startup_notify,
            'theme': cfg.theme,
        }

    # ---- sending -------------------------------------------------------

    def pick_files(self) -> None:
        paths = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True)
        self._send(list(paths or []))

    def send_clipboard(self) -> bool:
        return self._hub.send_clipboard(ClipboardUtil)

    def _send(self, paths: list[str]) -> None:
        self._skipped += self._hub.send_files(paths)[1]

    def _on_drop(self, event: dict) -> None:
        files = event.get('dataTransfer', {}).get('files', [])
        self._send([f['pywebviewFullPath'] for f in files if f.get('pywebviewFullPath')])

    # ---- items ---------------------------------------------------------

    def open_item(self, item_id: str) -> bool:
        item = self._hub.get(item_id)
        if item and item['link']:
            return webbrowser.open(item['link'])
        if item is None or not os.path.exists(item['path']):
            return False
        if is_openable(item['path']):
            os.startfile(item['path'])
        else:
            self.reveal_item(item_id)
        return True

    def reveal_item(self, item_id: str) -> bool:
        item = self._hub.get(item_id)
        if item is None or not os.path.exists(item['path']):
            return False
        show_in_folder(item['path'])
        return True

    def copy_item(self, *item_ids: str) -> bool:
        """Put a text on the clipboard, or one or more files."""
        items = [item for item in map(self._hub.get, item_ids) if item]
        if items and items[0]['kind'] == 'text':
            return ClipboardUtil.set_text(items[0]['text'])[0]
        return ClipboardUtil.set_files([item['path'] for item in items if os.path.isfile(item['path'])])[0]

    def remove_item(self, item_id: str) -> None:
        self._hub.remove(item_id)

    def clear_items(self) -> None:
        self._hub.clear()

    # ---- settings ------------------------------------------------------

    def choose_folder(self) -> str | None:
        current = self._config.save_path
        picked = self._window.create_file_dialog(
            webview.FileDialog.FOLDER, directory=current if os.path.isdir(current) else '')
        return picked[0] if picked else None

    def save(self, changes: dict) -> dict:
        """Apply a partial settings change. Returns fresh settings or an error code."""
        cfg = self._config
        old_key, old_port = cfg.key, cfg.port
        try:
            key = str(changes.get('key', cfg.key)).strip()
            if not key:
                return {'error': 'key_empty'}
            # HTTP headers and the Shortcut both need plain characters.
            if not key.isascii() or not key.isprintable():
                return {'error': 'key_chars'}
            port = str(changes.get('port', cfg.port)).strip()
            if not port.isascii() or not port.isdigit() or not 1 <= int(port) <= 65535:
                return {'error': 'port_range'}
            save_path = str(changes['save_path']).strip() if 'save_path' in changes else None
            if save_path and not os.path.isdir(save_path):
                return {'error': 'folder_missing'}

            auto_start = bool(changes.get('auto_start', cfg.auto_start))
            cfg.save_settings(
                key=key,
                port=int(port),
                save_path=save_path,
                auto_start=auto_start,
                startup_notify=bool(changes.get('startup_notify', cfg.startup_notify)),
                persist_device_id=True,
            )
            if cfg.key != old_key:
                self._hub.revoke()
            if 'auto_start' in changes:
                set_startup_enabled(auto_start, self._entry_script)
            if 'theme' in changes:
                cfg.set_theme(changes['theme'])
                set_page_theme(cfg.theme)
        except Exception as e:
            return {'error': 'save_failed', 'detail': str(e)}
        return {'settings': self._settings(), 'restart': cfg.port != old_port}

    def new_key(self) -> dict:
        return self.save({'key': Config.new_key()})

    def allow_network(self) -> dict:
        try:
            ensure_network_permission(self._network()['port'])
        except Exception as e:
            return {'ok': False, 'detail': str(e)}
        return {'ok': True}

    def finish_setup(self) -> None:
        self._first_run = False

    def restart(self) -> None:
        restart_application(self._entry_script)

    def open_github(self) -> None:
        webbrowser.open(GITHUB_URL)

    # ---- window --------------------------------------------------------

    def _is_maximized(self) -> bool:
        return str(self._window.native.WindowState) == 'Maximized'

    def minimize(self) -> None:
        self._window.minimize()

    def toggle_maximized(self) -> None:
        if self._is_maximized():
            self._window.restore()
        else:
            self._window.maximize()

    def hide(self) -> None:
        """Closing only hides the window; the tray icon keeps the app receiving."""
        self._window.hide()


def running_window() -> int | None:
    """Handle of the window another copy of the app already owns, also while it sits in the tray."""
    found = []

    def check(handle, _):
        # The class check skips an Explorer window showing a folder with the same name.
        if win32gui.GetWindowText(handle) == WINDOW_TITLE and win32gui.GetClassName(handle).startswith('WindowsForms'):
            found.append(handle)

    win32gui.EnumWindows(check, None)
    return found[0] if found else None


def bring_to_front(handle: int) -> None:
    win32gui.ShowWindow(handle, win32con.SW_RESTORE if win32gui.IsIconic(handle) else win32con.SW_SHOW)
    try:
        win32gui.SetForegroundWindow(handle)
    except win32gui.error:
        # Windows refuses this while the user is busy in another window. The window is visible, which is enough.
        logging.info('Windows kept the running window in the background')


def tray_icon(window: 'DesktopWindow') -> Icon:
    menu = Menu(
        MenuItem('Open AirDrop', lambda: window.show(), default=True),
        MenuItem('Exit', lambda: window.quit()),
    )
    icon = Icon(WINDOW_TITLE, Image.open(os.path.join(STATIC_DIR, 'icon.ico')), WINDOW_TITLE, menu)
    # pystray answers 0 to every message it does not know. For this one, 0 stops Windows from restarting.
    icon._message_handlers[win32con.WM_QUERYENDSESSION] = lambda *_: 1
    return icon


class DesktopWindow:
    def __init__(self, api: Api, hidden: bool = False):
        self._quitting = threading.Event()
        self._window = webview.create_window(
            WINDOW_TITLE,
            asset_server('desktop.html'),
            js_api=api,
            width=1000,
            height=700,
            min_size=(820, 600),
            hidden=hidden,
            background_color=WINDOW_BG.get(api._config.theme, WINDOW_BG['light']),
        )
        self._api = api
        api._window = self._window
        self._window.events.closing += self._on_closing
        self._window.events.before_show += self._let_windows_shut_down
        self._window.events.before_show += lambda: theme_from_the_start(self._window, api)
        self._window.events.before_show += self._let_the_page_draw_the_title_bar
        self._window.events.maximized += self._show_whether_maximized
        self._window.events.restored += self._show_whether_maximized
        self._window.events.loaded += self._on_loaded

    def _on_loaded(self):
        self._window.dom.document.events.drop += DOMEventHandler(self._api._on_drop, prevent_default=True)

    def _let_the_page_draw_the_title_bar(self):
        handle, view = self._window.native.Handle.ToInt32(), self._window.native.browser.webview

        def allow_drag_areas(*_):
            try:
                view.CoreWebView2.Settings.IsNonClientRegionSupportEnabled = True
            except Exception:
                logging.warning('This WebView2 has no drag areas, so the title bar of Windows stays')
                restore_title_bar(handle)

        remove_title_bar(handle)
        view.CoreWebView2InitializationCompleted += allow_drag_areas

    def _show_whether_maximized(self):
        maximized = json.dumps(self._api._is_maximized())
        self._window.run_js(f"dispatchEvent(new CustomEvent('maximized', {{ detail: {maximized} }}))")

    def _let_windows_shut_down(self):
        # _on_closing refuses every close, which would also hold up a shutdown or restart of the PC.
        def on_form_closing(_, args):
            if str(args.CloseReason) == 'WindowsShutDown':
                args.Cancel = False

        self._window.native.FormClosing += on_form_closing

    def _on_closing(self):
        # Closing only hides the window; the tray icon keeps the app receiving.
        if self._quitting.is_set():
            return True
        threading.Thread(target=self._window.hide, daemon=True).start()
        return False

    def show(self):
        self._window.show()
        self._window.restore()

    def quit(self):
        self._quitting.set()
        for window in list(webview.windows):
            window.destroy()

    def run(self):
        webview.start(icon=os.path.join(STATIC_DIR, 'icon.ico'))
