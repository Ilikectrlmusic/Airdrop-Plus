"""A window without the title bar of Windows. The page draws its own; Windows still moves, sizes, snaps and shadows it."""
import ctypes
from ctypes import wintypes

WM_WINDOWPOSCHANGING, WM_WINDOWPOSCHANGED, WM_NCCALCSIZE = 0x0046, 0x0047, 0x0083
SWP_NOSIZE, SWP_NOMOVE = 0x0001, 0x0002
FRAME_CHANGED = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020  # keeps size, place, order and focus
SM_CYSIZEFRAME, SM_CXPADDEDBORDER = 32 + 1, 92
ABM_GETSTATE, ABM_GETAUTOHIDEBAREX, ABS_AUTOHIDE = 4, 11, 1

Procedure = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, ctypes.c_size_t, ctypes.c_size_t)
_user32, _shell32, _comctl32 = ctypes.WinDLL('user32'), ctypes.WinDLL('shell32'), ctypes.WinDLL('comctl32')
_comctl32.SetWindowSubclass.argtypes = (wintypes.HWND, Procedure, ctypes.c_size_t, ctypes.c_size_t)
_comctl32.RemoveWindowSubclass.argtypes = (wintypes.HWND, Procedure, ctypes.c_size_t)
_comctl32.DefSubclassProc.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
_comctl32.DefSubclassProc.restype = ctypes.c_ssize_t
_user32.SetWindowPos.argtypes = (wintypes.HWND, wintypes.HWND, *(ctypes.c_int,) * 4, wintypes.UINT)


class WindowPos(ctypes.Structure):
    _fields_ = [('window', wintypes.HWND), ('after', wintypes.HWND), *((name, ctypes.c_int) for name in ('x', 'y', 'width', 'height')),
                ('flags', wintypes.UINT)]


class AppBar(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('window', wintypes.HWND), ('message', wintypes.UINT),
                ('edge', wintypes.UINT), ('rect', wintypes.RECT), ('param', wintypes.LPARAM)]


def _leave_room_for_hidden_taskbar(rect) -> None:
    """A taskbar that hides itself only comes back when the pointer touches its edge of the screen."""
    bar = AppBar(size=ctypes.sizeof(AppBar))
    if not _shell32.SHAppBarMessage(ABM_GETSTATE, ctypes.byref(bar)) & ABS_AUTOHIDE:
        return
    for edge, side in enumerate(('left', 'top', 'right', 'bottom')):
        bar = AppBar(size=ctypes.sizeof(AppBar), edge=edge, rect=rect)
        if _shell32.SHAppBarMessage(ABM_GETAUTOHIDEBAREX, ctypes.byref(bar)):
            setattr(rect, side, getattr(rect, side) + (2 if edge < 2 else -2))


_settling: set[int] = set()


@Procedure
def _procedure(window, message, wparam, lparam, _id, _data):
    if message == WM_WINDOWPOSCHANGING and window in _settling:
        # Windows Forms answers every restore by sizing the window once more, with a title bar added to its height.
        WindowPos.from_address(lparam).flags |= SWP_NOSIZE | SWP_NOMOVE
    if message == WM_WINDOWPOSCHANGED:
        _settling.add(window)
        result = _comctl32.DefSubclassProc(window, message, wparam, lparam)
        _settling.discard(window)
        return result
    if message != WM_NCCALCSIZE or not wparam:
        return _comctl32.DefSubclassProc(window, message, wparam, lparam)
    rect = wintypes.RECT.from_address(lparam)
    top = rect.top
    result = _comctl32.DefSubclassProc(window, message, wparam, lparam)
    # The other three sides keep the invisible borders that size the window.
    rect.top = top
    if _user32.IsZoomed(window):
        # A maximized window is larger than the screen by its borders.
        dpi = _user32.GetDpiForWindow(window)
        rect.top += sum(_user32.GetSystemMetricsForDpi(metric, dpi) for metric in (SM_CYSIZEFRAME, SM_CXPADDEDBORDER))
        _leave_room_for_hidden_taskbar(rect)
    return result


def remove_title_bar(window: int) -> None:
    """Has to run on the thread of the window, like the way back."""
    _comctl32.SetWindowSubclass(window, _procedure, 1, 0)
    _user32.SetWindowPos(window, None, 0, 0, 0, 0, FRAME_CHANGED)


def restore_title_bar(window: int) -> None:
    _comctl32.RemoveWindowSubclass(window, _procedure, 1)
    _user32.SetWindowPos(window, None, 0, 0, 0, 0, FRAME_CHANGED)

