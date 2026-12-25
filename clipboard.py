import base64
import io
import os
import struct

import pyperclip
import win32con
from win32clipboard import (
    CloseClipboard, EmptyClipboard, GetClipboardData, IsClipboardFormatAvailable, OpenClipboard, SetClipboardData)
from PIL import Image, ImageGrab

from enum import Enum


class ClipboardType(Enum):
    TEXT = 'text'
    IMG = 'img'
    FILE = 'file'

class ClipboardUtil:
    @staticmethod
    def get_content(con) -> tuple[bool, any]:
        """
        Read the clipboard in one format.
        :param con: win32con.xxx
        :return: success, contents or exception
        """
        if not IsClipboardFormatAvailable(con):
            return False, None
        OpenClipboard()
        try:
            res = GetClipboardData(con)
        except Exception as e:
            return False, e
        finally:
            CloseClipboard()
        return True, res

    @staticmethod
    def get_files() -> tuple[bool, any]:
        """
        Files copied in Explorer.
        :return: success, contents or exception
        """
        success, res = ClipboardUtil.get_content(win32con.CF_HDROP)
        if not success:
            return False, res
        file_path_list = [file for file in res if os.path.exists(file) and not os.path.isdir(file)]
        return True, file_path_list

    @staticmethod
    def get_text() -> tuple[bool, any]:
        """
        Copied text.
        :return: success, contents or exception
        """
        return ClipboardUtil.get_content(win32con.CF_UNICODETEXT)

    @staticmethod
    def set_text(text: str) -> tuple[bool, any]:
        """
        Put text on the clipboard.
        :return: success, error message or None
        """
        try:
            pyperclip.copy(text)
        except Exception as e:
            return False, str(e)
        return True, None

    @staticmethod
    def set_files(paths: list[str]) -> tuple[bool, any]:
        """
        Copy files the way Ctrl+C in Explorer does, to paste into a folder, a chat or an email.
        :return: success, error message or None
        """
        names = ''.join(os.path.abspath(path) + '\0' for path in paths)
        if not names:
            return False, 'No files'
        # Windows calls this DROPFILES: a header of 20 bytes, then the names in UTF-16, then an empty name.
        data = struct.pack('<5i', 20, 0, 0, 0, 1) + (names + '\0').encode('utf-16-le')
        try:
            OpenClipboard()
            try:
                EmptyClipboard()
                SetClipboardData(win32con.CF_HDROP, data)
            finally:
                CloseClipboard()
        except Exception as e:  # Another program is using the clipboard right now.
            return False, str(e)
        return True, None

    @staticmethod
    def get_img_base64() -> tuple[bool, str]:
        """
        A copied image as base64 PNG.
        :return: success, base64 PNG or error message
        """
        img = ImageGrab.grabclipboard()
        if not isinstance(img, Image.Image):  # None, or a list when files or folders are copied
            return False, 'No image copied'
        output_buffer = io.BytesIO()
        img.save(output_buffer, format='PNG')
        img_bytes = output_buffer.getvalue()
        base64_str = base64.b64encode(img_bytes).decode('utf-8')
        return True, base64_str
