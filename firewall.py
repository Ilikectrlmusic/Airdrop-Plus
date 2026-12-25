"""Windows Firewall: whether it keeps phones out, and letting them in."""
import logging
import os
import subprocess
import time
from functools import lru_cache

import psutil
import pythoncom
import win32com.client

from win_elevate import TASK_CONFIGURE_FIREWALL, run_elevated_task

RULE_INBOUND = "AirDrop Inbound"
RULE_OUTBOUND = "AirDrop Outbound"
# In a virtualenv sys.executable is only a launcher; the firewall sees the real process.
PROGRAM = psutil.Process().exe()
SECONDS_BETWEEN_QUESTIONS = 5
# Values of the Windows Firewall API.
ANY_IP, TCP = 2, 6
INBOUND, BLOCK = 1, 0


@lru_cache(maxsize=1)
def _ask_windows(port: int, _moment: int) -> bool:
    pythoncom.CoInitialize()
    try:
        allowed, _ = win32com.client.Dispatch("HNetCfg.FwMgr").IsPortAllowed(PROGRAM, ANY_IP, port, "", TCP)
        return not allowed
    except pythoncom.com_error:
        # Without its firewall service Windows blocks nothing either.
        logging.debug("Windows Firewall did not answer", exc_info=True)
        return False
    finally:
        pythoncom.CoUninitialize()


def is_blocked(port: int) -> bool:
    """Whether a rule keeps phones out.

    Windows adds such a rule when its own question is cancelled, and then never asks again.
    The window wants to know several times a second, so the answer is kept for a few seconds.
    """
    return _ask_windows(port, int(time.monotonic() // SECONDS_BETWEEN_QUESTIONS))


def _blocks(program_path: str) -> list:
    program = os.path.normcase(program_path)
    return [
        rule for rule in win32com.client.Dispatch("HNetCfg.FwPolicy2").Rules
        if rule.Action == BLOCK and rule.Direction == INBOUND
        and os.path.normcase(rule.ApplicationName or "") == program
    ]


def _run_netsh(arguments: list[str], check: bool = False):
    creationflags = 0
    startupinfo = None
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0

    completed = subprocess.run(
        ["netsh", *arguments],
        capture_output=True,
        text=True,
        creationflags=creationflags,
        startupinfo=startupinfo,
    )
    if check and completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        if detail:
            raise RuntimeError(detail)
        raise RuntimeError(f"netsh failed with exit code {completed.returncode}")
    return completed


def configure_network_permission(program_path: str):
    """Runs with administrator rights, in a process of its own."""
    app_path = os.path.abspath(program_path or "")
    if app_path == "" or not os.path.exists(app_path):
        raise FileNotFoundError(f"Program not found: {app_path}")

    # A block beats every permission.
    for rule in _blocks(app_path):
        rule.Enabled = False

    for name, direction in ((RULE_INBOUND, "in"), (RULE_OUTBOUND, "out")):
        _run_netsh(["advfirewall", "firewall", "delete", "rule", f"name={name}", f"program={app_path}"])
        _run_netsh(
            ["advfirewall", "firewall", "add", "rule", f"name={name}", f"dir={direction}", "action=allow",
             f"program={app_path}", "profile=any", "enable=yes"],
            check=True,
        )


def ensure_network_permission(port: int):
    """Windows asks the user first (UAC)."""
    exit_code = run_elevated_task(TASK_CONFIGURE_FIREWALL, PROGRAM)
    if exit_code != 0:
        raise PermissionError(f"Windows did not change its firewall (exit code {exit_code}).")

    _ask_windows.cache_clear()
    if is_blocked(port):
        raise PermissionError(
            "Windows still blocks AirDrop. Open Windows Security, Firewall & network protection, "
            "Allow an app through firewall, and tick AirDrop."
        )
