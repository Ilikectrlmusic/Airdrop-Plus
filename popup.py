"""The notification card: a small see-through window in the corner of the screen.

It takes the place of Windows' own notifications, which can neither copy what
arrived nor follow a running transfer. web/popup.html draws it.
"""
import ctypes
import functools
import json
import logging
import os
import threading
from ctypes import wintypes
from typing import Callable

import webview
import win32con
import win32gui

from desktop_ui import Api, DesktopWindow, asset_server, is_openable, theme_from_the_start
from hub import Hub, is_image_name
from notifier import INotifier, Notifier
from utils import is_screen_reader_on

# The card itself is smaller. Around it is room for its shadow and for the hop it starts with.
WIDTH, HEIGHT = 404, 120
# Most transfers are over sooner, and then only their result is worth a card.
RECEIVING_DELAY_SECONDS = 0.7
MAX_TEXT_CHARS = 300
MAX_PICTURES = 3
MAX_DOCK_HEIGHT = 120
MIN_SECONDS = 7

DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMSBT_NONE = 1
DWM_BB_ENABLE_AND_REGION = 3
EVENT_SYSTEM_FOREGROUND = 3
FrontChanged = ctypes.WINFUNCTYPE(
    None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND, wintypes.LONG, wintypes.LONG, wintypes.DWORD, wintypes.DWORD)
FULL_SCREEN_STATES = (2, 3, 4)  # QUNS_BUSY, QUNS_RUNNING_D3D_FULL_SCREEN, QUNS_PRESENTATION_MODE


class BlurBehind(ctypes.Structure):
    _fields_ = [('flags', wintypes.DWORD), ('enable', wintypes.BOOL), ('region', wintypes.HRGN),
                ('on_maximized', wintypes.BOOL)]


def _is_full_screen() -> bool:
    """A film, a game or a presentation is on. Windows holds its own notifications back then, too."""
    state = ctypes.c_int()
    ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
    return state.value in FULL_SCREEN_STATES


def _seconds_to_stay() -> int:
    """People who need more time to read can choose that in Windows' accessibility settings."""
    seconds = wintypes.ULONG()
    ctypes.windll.user32.SystemParametersInfoW(0x2016, 0, ctypes.byref(seconds), 0)  # SPI_GETMESSAGEDURATION
    return max(MIN_SECONDS, seconds.value)


def _corner(own_handle: int, width: int) -> tuple[int, int]:
    """Right and bottom end of the free space on the main screen, above the taskbar."""
    area = wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(win32con.SPI_GETWORKAREA, 0, ctypes.byref(area), 0)
    ends = [area.bottom]

    def look_for_dock(handle, _):
        # Docks that replace the taskbar lie on top of the work area instead of making it smaller.
        try:
            left, top, right, bottom = win32gui.GetWindowRect(handle)
            is_on_top = win32gui.GetWindowLong(handle, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOPMOST
        except win32gui.error:
            return  # closed in the meantime
        if (is_on_top and win32gui.IsWindowVisible(handle) and handle != own_handle
                and area.bottom - MAX_DOCK_HEIGHT < top < area.bottom <= bottom
                and left < area.right and right > area.right - width):
            ends.append(top)

    win32gui.EnumWindows(look_for_dock, None)
    return area.right, min(ends)


def _or_read_aloud(show: Callable[..., None]) -> Callable[..., None]:
    """The card never takes the focus, so a screen reader would not say a word. It does read Windows' notifications."""
    @functools.wraps(show)
    def choose(self: 'Popup', *args, **kwargs) -> None:
        if is_screen_reader_on():
            getattr(self._spoken, show.__name__)(*args, **kwargs)
        else:
            show(self, *args, **kwargs)
    return choose


class Popup(INotifier):
    """Shows one card at a time. The newest replaces the one before."""

    def __init__(self, hub: Hub):
        self._hub = hub
        self._spoken = Notifier()
        self._api: Api | None = None
        self._app: DesktopWindow | None = None
        self._window: webview.Window | None = None
        self._lock = threading.RLock()
        self._loaded = False
        self._card: dict | None = None
        self._on_screen = 0
        self._front = 0

    # ---- what the rest of the app reports --------------------------------

    @_or_read_aloud
    def notify(self, title: str, msg: str) -> None:
        self._show({'kind': 'message', 'title': title, 'text': msg})

    @_or_read_aloud
    def show_received(self, items: tuple[dict, ...]) -> None:
        last = items[-1]
        ids = [item['id'] for item in items]
        if last['kind'] == 'text':
            phone = self._hub.snapshot()['phone'] or {}
            self._show({
                'kind': 'text',
                'ids': ids,
                'text': last['text'][:MAX_TEXT_CHARS],
                'link': last['link'],
                'only_link': last['only_link'],
                'phone': phone.get('name', 'phone'),
            })
            return
        folder = os.path.dirname(last['path'])
        self._show({
            'kind': 'files',
            'ids': ids,
            'images': [item['id'] for item in items if item['media']][-MAX_PICTURES:],
            'photos': all(is_image_name(item['name']) for item in items),
            'name': last['name'],
            'size': sum(item['size'] for item in items),
            'folder': os.path.basename(folder) or folder,
            'openable': len(items) == 1 and is_openable(last['path']),
        })

    @_or_read_aloud
    def show_future_files(self, folder: str | None, filename_list: list[str], to_mobile: bool) -> None:
        if to_mobile:
            self.notify('Sent to your phone', ', '.join(filename_list))
            return
        timer = threading.Timer(RECEIVING_DELAY_SECONDS, self._show_receiving, (filename_list,))
        timer.daemon = True
        timer.start()

    def _show_receiving(self, names: list[str]) -> None:
        with self._lock:
            # Checked under the lock, so this can never cover the result of the same transfer.
            if names and self._hub.snapshot()['incoming']:
                self._show({'kind': 'receiving', 'total': len(names), 'name': names[0]})

    # ---- the window ------------------------------------------------------

    def open(self, api: Api, app: DesktopWindow) -> None:
        """Create the window, out of sight for now. Call it before webview.start()."""
        self._api, self._app = api, app
        self._window = webview.create_window(
            'AirDrop notification',
            asset_server('popup.html'),
            width=WIDTH,
            height=HEIGHT,
            min_size=(10, 10),
            hidden=True,
            focus=False,
            on_top=True,
            frameless=True,
            easy_drag=False,
            shadow=False,
        )
        self._window.expose(
            api.open_item, api.reveal_item, api.thumb, self.copy_item, self.incoming, self.open_app, self.hide_card)
        self._window.events.before_show += self._make_see_through
        self._window.events.before_show += self._watch_front
        self._window.events.before_show += lambda: theme_from_the_start(self._window, api)
        self._window.events.loaded += self._on_loaded

    def _handle(self) -> int:
        return self._window.native.Handle.ToInt32()

    def _make_see_through(self) -> None:
        # pywebview's own `transparent` takes the focus away from the user's work every time.
        from System.Drawing import Color

        native, handle = self._window.native, self._handle()
        native.BackColor = Color.Black
        native.browser.webview.DefaultBackgroundColor = Color.Transparent
        style = win32gui.GetWindowLong(handle, win32con.GWL_EXSTYLE) & ~win32con.WS_EX_APPWINDOW
        win32gui.SetWindowLong(
            handle, win32con.GWL_EXSTYLE, style | win32con.WS_EX_TOOLWINDOW | win32con.WS_EX_NOACTIVATE)

        # An empty region blurs nothing, but makes Windows respect the transparency of every pixel.
        create_region = ctypes.windll.gdi32.CreateRectRgn
        create_region.restype = wintypes.HRGN
        blur = BlurBehind(DWM_BB_ENABLE_AND_REGION, True, create_region(0, 0, -1, -1), False)
        ctypes.windll.dwmapi.DwmEnableBlurBehindWindow(handle, ctypes.byref(blur))

    def _watch_front(self) -> None:
        """Keep track of the window the user works in. The browser in the card takes the focus from it on a click."""
        handle, self._front = self._handle(), win32gui.GetForegroundWindow()

        def changed(_hook, _event, window, *_) -> None:
            if window != handle:
                self._front = window

        self._front_changed = FrontChanged(changed)  # kept, because Windows goes on calling it
        ctypes.windll.user32.SetWinEventHook(
            EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND, None, self._front_changed, 0, 0, 0)

    def _give_focus_back(self) -> None:
        if win32gui.GetForegroundWindow() != self._handle():
            return
        try:
            win32gui.SetForegroundWindow(self._front)
        except win32gui.error:
            logging.info('The window the user worked in is gone')

    def _on_loaded(self) -> None:
        with self._lock:
            self._loaded = True
            self._present()

    def _show(self, card: dict) -> None:
        with self._lock:
            serial = self._card['serial'] + 1 if self._card else 1
            self._card = {**card, 'serial': serial, 'stay': _seconds_to_stay()}
            self._present()

    def _present(self) -> None:
        # A card that comes before the page is ready waits for _on_loaded.
        if self._card is None or not self._loaded or _is_full_screen():
            return
        handle = self._handle()
        scale = ctypes.windll.user32.GetDpiForWindow(handle) / 96
        width, height = round(WIDTH * scale), round(HEIGHT * scale)
        right, bottom = _corner(handle, width)
        # pywebview asks for the Mica material in dark mode, which would show as a grey box.
        none = ctypes.c_int(DWMSBT_NONE)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            handle, DWMWA_SYSTEMBACKDROP_TYPE, ctypes.byref(none), ctypes.sizeof(none))
        win32gui.SetWindowPos(
            handle, win32con.HWND_TOPMOST, right - width, bottom - height, width, height, win32con.SWP_NOACTIVATE)
        self._on_screen = self._card['serial']
        win32gui.ShowWindow(handle, win32con.SW_SHOWNOACTIVATE)
        self._window.run_js(f'showCard({json.dumps(self._card)})')

    # ---- called by the page ----------------------------------------------

    def incoming(self) -> dict | None:
        return self._hub.snapshot()['incoming']

    def copy_item(self, *item_ids: str) -> bool:
        copied = self._api.copy_item(*item_ids)
        # The next Ctrl+V belongs to the window the user came from.
        self._give_focus_back()
        return copied

    def open_app(self) -> None:
        self._app.show()

    def hide_card(self, serial: int) -> None:
        with self._lock:
            # Not self._card, which may be one that a film kept away. A window left behind would swallow clicks.
            if serial == self._on_screen:
                self._give_focus_back()
                win32gui.ShowWindow(self._handle(), win32con.SW_HIDE)
