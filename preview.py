"""Previews drawn by Windows, the same ones Explorer shows: videos, HEIC photos, PDFs and more."""
import ctypes
import os
from ctypes import wintypes

import pythoncom
import win32gui
import win32ui
from PIL import Image

IMAGE_FACTORY = pythoncom.MakeIID('{BCC18B79-BA16-442F-80C4-8A59C30C463B}')
THUMBNAIL_ONLY = 0x8  # fail instead of returning the icon of the program that opens the file
GET_IMAGE, RELEASE = 3, 2  # places in the function table of IShellItemImageFactory

_create_item = ctypes.WinDLL('shell32').SHCreateItemFromParsingName
_create_item.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p)]
_create_item.restype = ctypes.HRESULT


def _method(item: ctypes.c_void_p, place: int, *types):
    table = ctypes.cast(item, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *types)(table[place])


def windows_preview(path: str, size: int) -> Image.Image | None:
    """None when Windows has no preview for this file, for example without the codec of a video."""
    pythoncom.CoInitialize()
    try:
        item = ctypes.c_void_p()
        _create_item(os.path.abspath(path), None, bytes(IMAGE_FACTORY), ctypes.byref(item))
        try:
            bitmap = wintypes.HBITMAP()
            _method(item, GET_IMAGE, wintypes.SIZE, ctypes.c_int, ctypes.POINTER(wintypes.HBITMAP))(
                item, wintypes.SIZE(size, size), THUMBNAIL_ONLY, ctypes.byref(bitmap))
        finally:
            _method(item, RELEASE)(item)
        try:
            picture = win32ui.CreateBitmapFromHandle(bitmap.value)
            info = picture.GetInfo()
            return Image.frombuffer(
                'RGB', (info['bmWidth'], info['bmHeight']), picture.GetBitmapBits(True), 'raw', 'BGRX', 0, 1).copy()
        finally:
            win32gui.DeleteObject(bitmap.value)
    except OSError:
        return None
    finally:
        pythoncom.CoUninitialize()
