import logging
import os
import sys
import winreg
from typing import Optional


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "AirDrop"
# AirDrop Plus, the app this one grew from. It listens on the same port, so only one of the two can start.
OLD_VALUE_NAME = "AirDropPlus"
# Windows starts the app with this so it waits in the tray instead of opening a window.
BACKGROUND_FLAG = "--background"


def _build_startup_command(entry_script: Optional[str] = None) -> str:
    if getattr(sys, 'frozen', False):
        return f'"{sys.executable}" {BACKGROUND_FLAG}'
    script_path = os.path.abspath(entry_script or sys.argv[0])
    return f'"{sys.executable}" "{script_path}" {BACKGROUND_FLAG}'


def set_startup_enabled(enabled: bool, entry_script: Optional[str] = None):
    # A fresh Windows account does not have this key yet.
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, _build_startup_command(entry_script))
        try:
            winreg.DeleteValue(key, OLD_VALUE_NAME if enabled else VALUE_NAME)
        except FileNotFoundError:
            pass


def repair_startup(enabled: bool) -> None:
    """Make the startup entry match the setting and point at this program.

    An update, a moved folder or a cleanup tool can leave it missing or pointing nowhere.
    """
    if not getattr(sys, 'frozen', False):
        # Started from source, which must not take over the installed app's entry.
        return
    try:
        set_startup_enabled(enabled)
    except OSError:
        logging.exception('Could not update the startup entry')
