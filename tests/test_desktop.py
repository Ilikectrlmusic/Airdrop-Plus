import threading
import unittest
from unittest.mock import Mock

import win32con
import win32gui

from desktop_ui import tray_icon


class TrayTests(unittest.TestCase):
    def test_tray_lets_windows_restart(self):
        icon = tray_icon(Mock())
        ready = threading.Event()
        # A setup of our own keeps the icon invisible while the test runs.
        icon.run_detached(setup=lambda _: ready.set())
        self.addCleanup(icon.stop)
        self.assertTrue(ready.wait(5))
        self.assertTrue(win32gui.SendMessage(icon._hwnd, win32con.WM_QUERYENDSESSION, 0, 0))


if __name__ == '__main__':
    unittest.main()
