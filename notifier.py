import os
import subprocess
import threading
from abc import ABC, abstractmethod
from typing import Optional

from win10toast import ToastNotifier
from windows_toasts import (
    InteractableWindowsToaster,
    Toast,
    ToastActivatedEventArgs,
    ToastButton,
    ToastDisplayImage,
)

import utils

MAX_TEXT_CHARS = 240


class INotifier(ABC):
    @abstractmethod
    def notify(self, title: str, msg: str):
        pass

    @abstractmethod
    def show_received(self, items: tuple[dict, ...]) -> None:
        """One text, or the files of one transfer, as the hub keeps them."""

    @abstractmethod
    def show_future_files(self, folder: Optional[str], filename_list: list, to_mobile: bool):
        pass


def _received_words(items: tuple[dict, ...]) -> tuple[str, str]:
    if items[-1]['kind'] == 'text':
        return 'Text received', items[-1]['text'][:MAX_TEXT_CHARS]
    title = 'File received' if len(items) == 1 else f'{len(items)} files received'
    return title, ', '.join(item['name'] for item in items)


class BasicNotifier(INotifier):
    def __init__(self):
        self.notifier = ToastNotifier()

    def notify(self, title: str, msg: str):
        self.notifier.show_toast(str(title), str(msg), threaded=True)

    def show_received(self, items: tuple[dict, ...]) -> None:
        self.notify(*_received_words(items))

    def show_future_files(self, folder: Optional[str], filename_list: list, to_mobile: bool):
        num_files = len(filename_list)
        if num_files == 0:
            raise ValueError("File list cannot be empty")
        msg = ", ".join(filename_list)
        action = "sending" if to_mobile else "receiving"
        title = f"Start {action} {num_files} files"
        self.notify(title, msg)


class Notifier(INotifier):
    def __init__(self):
        self._toaster_local = threading.local()

    def _get_toaster(self) -> InteractableWindowsToaster:
        toaster = getattr(self._toaster_local, "toaster", None)
        if toaster is None:
            toaster = InteractableWindowsToaster("", "Microsoft.Windows.Explorer")
            self._toaster_local.toaster = toaster
        return toaster

    @staticmethod
    def _normalize_path(path: str) -> str:
        raw = str(path or "").strip()
        if raw == "":
            return ""
        return os.path.normpath(os.path.abspath(os.path.expandvars(os.path.expanduser(raw))))

    @classmethod
    def _open_folder_path(cls, path: str) -> None:
        folder_path = cls._normalize_path(path)
        if folder_path == "":
            return

        target_path = folder_path
        if not os.path.isdir(target_path) and os.path.isfile(target_path):
            target_path = os.path.dirname(target_path)

        if target_path == "":
            return

        os.startfile(target_path)

    @classmethod
    def _select_path(cls, path: str) -> None:
        target_path = cls._normalize_path(path)
        if target_path == "":
            return

        if os.path.exists(target_path):
            subprocess.Popen(["explorer", "/select,", target_path])
            return

        parent_dir = os.path.dirname(target_path)
        if parent_dir and os.path.isdir(parent_dir):
            os.startfile(parent_dir)

    @staticmethod
    def _button_callback(args: ToastActivatedEventArgs):
        if "=" not in args.arguments:
            return
        action, arg = args.arguments.split("=", 1)
        if action == "select":
            Notifier._select_path(arg)
        elif action == "open":
            Notifier._open_folder_path(arg)

    def notify(self, title: str, msg: str):
        self.clear_toasts()
        toast = Toast([str(title), str(msg)])
        self._get_toaster().show_toast(toast)

    def clear_toasts(self):
        toaster = self._get_toaster()
        toaster.clear_scheduled_toasts()
        toaster.clear_toasts()

    def show_received(self, items: tuple[dict, ...]) -> None:
        self.clear_toasts()
        toast = Toast(list(_received_words(items)))
        path = items[-1]["path"]
        if path:
            if len(items) == 1 and utils.is_image_file(path):
                toast.AddImage(ToastDisplayImage.fromPath(path))
            toast.AddAction(ToastButton("Open Folder", arguments=f"select={path}"))
            toast.AddAction(ToastButton("Close", arguments="ignore="))
            toast.on_activated = self._button_callback
        self._get_toaster().show_toast(toast)

    def show_future_files(self, folder: Optional[str], filename_list: list, to_mobile: bool):
        self.clear_toasts()
        num_files = len(filename_list)
        if num_files == 0:
            raise ValueError("File list cannot be empty")
        if to_mobile:
            title = f"Start sending {num_files} files"
        else:
            title = f"Start receiving {num_files} files"
        toast = Toast([title, ", ".join(filename_list)])
        if not to_mobile and folder:
            toast.AddAction(ToastButton("Open Folder", arguments=f"open={folder}"))
            toast.AddAction(ToastButton("Close", arguments="ignore="))
            toast.on_activated = self._button_callback
        self._get_toaster().show_toast(toast)


def create_notifier(basic: bool = True) -> INotifier:
    return BasicNotifier() if basic else Notifier()
