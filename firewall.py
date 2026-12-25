"""Windows Firewall: whether it keeps phones out, and letting them in."""
import logging
import os
import subprocess
import time
from contextlib import contextmanager
from functools import lru_cache
from typing import Iterator, NamedTuple

import psutil
import pythoncom
import pywintypes
import win32api
import win32com.client
import win32con
import win32event
import win32process
import winerror
from win32com.shell import shell, shellcon

# In a virtualenv sys.executable is only a launcher; the firewall sees the real process.
PROGRAM = psutil.Process().exe()
# The only program that ever gets administrator rights. AirDrop's own files can be changed without them,
# and a full path leaves no room for another netsh.
NETSH = os.path.join(win32api.GetSystemDirectory(), "netsh.exe")
# Unlike the names Windows gives, so a rule of this name lets phones in on every port and network.
OWN_RULE = "AirDrop for phones"
SECONDS_BETWEEN_QUESTIONS = 5
# Values of the Windows Firewall API.
ANY_IP, TCP = 2, 6
INBOUND, BLOCK = 1, 0


class Rule(NamedTuple):
    name: str
    program: str
    action: int


@contextmanager
def _com() -> Iterator[None]:
    """Every thread sets COM up for itself. Its objects have to be gone before this ends."""
    pythoncom.CoInitialize()
    try:
        yield
    finally:
        pythoncom.CoUninitialize()


@lru_cache(maxsize=1)
def _ask_windows(port: int, _moment: int) -> bool:
    with _com():
        try:
            allowed, _ = win32com.client.Dispatch("HNetCfg.FwMgr").IsPortAllowed(PROGRAM, ANY_IP, port, "", TCP)
            return not allowed
        except pythoncom.com_error:
            # Without its firewall service Windows blocks nothing either.
            logging.debug("Windows Firewall did not answer", exc_info=True)
            return False


def is_blocked(port: int) -> bool:
    """Whether a rule keeps phones out.

    Windows adds such a rule when its own question is cancelled, and then never asks again.
    The window wants to know several times a second, so the answer is kept for a few seconds.
    """
    return _ask_windows(port, int(time.monotonic() // SECONDS_BETWEEN_QUESTIONS))


def _own_rules() -> list[Rule]:
    """The rules about who reaches this program."""
    program = os.path.normcase(PROGRAM)
    return [
        Rule(rule.Name, rule.ApplicationName, rule.Action)
        for rule in win32com.client.Dispatch("HNetCfg.FwPolicy2").Rules
        if rule.Enabled and rule.Direction == INBOUND and os.path.normcase(rule.ApplicationName or "") == program
    ]


def _missing_change(rules: list[Rule]) -> list[str]:
    """What netsh has to do so that phones get in. Empty when they already do."""
    blocks = [rule for rule in rules if rule.action == BLOCK]
    if blocks:
        # A block beats every permission. Windows' own question leaves two of the same name, for TCP and for UDP,
        # and netsh changes every rule that fits.
        return ["set", "rule", f"name={blocks[0].name}", "dir=in", f"program={blocks[0].program}",
                "new", "action=allow", "profile=any"]
    if any(rule.name == OWN_RULE for rule in rules):
        return []
    return ["add", "rule", f"name={OWN_RULE}", "dir=in", "action=allow", f"program={PROGRAM}", "profile=any"]


def _run_as_administrator(program: str, *arguments: str) -> int:
    """Windows asks the user first. Returns the exit code."""
    try:
        process = shell.ShellExecuteEx(
            fMask=shellcon.SEE_MASK_NOCLOSEPROCESS,
            lpVerb="runas",
            lpFile=program,
            lpParameters=subprocess.list2cmdline(arguments),
            lpDirectory=os.path.dirname(program),
            nShow=win32con.SW_HIDE,
        )["hProcess"]
    except pywintypes.error as error:
        if error.winerror == winerror.ERROR_CANCELLED:
            raise PermissionError("Windows needs your permission for this. Click Allow again, then Yes.") from error
        raise
    win32event.WaitForSingleObject(process, win32event.INFINITE)
    return win32process.GetExitCodeProcess(process)


def ensure_network_permission(port: int) -> None:
    """Let phones in, on every network. Raises when Windows still keeps them out."""
    with _com():
        change = _missing_change(_own_rules())
        done = not change or _run_as_administrator(NETSH, "advfirewall", "firewall", *change) == 0

    _ask_windows.cache_clear()
    if not done or is_blocked(port):
        raise PermissionError(
            "Windows still blocks AirDrop. Open Windows Security, Firewall & network protection, "
            "Allow an app through firewall, and tick AirDrop."
        )
