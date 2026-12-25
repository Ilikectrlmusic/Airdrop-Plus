import unittest
from unittest.mock import Mock

import win32con
import win32gui

import window_frame
from desktop_ui import Api

GROWTH = 31


class FrameTests(unittest.TestCase):
    def setUp(self):
        def grow(handle, message, wparam, lparam):
            # What Windows Forms does on every restore.
            result = win32gui.DefWindowProc(handle, message, wparam, lparam)
            if self.restless:
                self.restless = False
                left, top, right, bottom = win32gui.GetWindowRect(handle)
                win32gui.SetWindowPos(handle, 0, left, top, right - left, bottom - top + GROWTH, win32con.SWP_NOZORDER)
            return result

        self.restless = False
        kind = win32gui.WNDCLASS()
        kind.lpszClassName = f'FrameTest{id(self)}'
        kind.lpfnWndProc = {win32con.WM_WINDOWPOSCHANGED: grow}
        win32gui.RegisterClass(kind)
        self.window = win32gui.CreateWindow(kind.lpszClassName, '', win32con.WS_OVERLAPPEDWINDOW, 100, 100, 600, 400, 0, 0, 0, None)
        self.addCleanup(win32gui.UnregisterClass, kind.lpszClassName, 0)
        self.addCleanup(win32gui.DestroyWindow, self.window)

    def borders(self):
        """How far the content stays away from each side of the window."""
        left, top, right, bottom = win32gui.GetWindowRect(self.window)
        x, y = win32gui.ClientToScreen(self.window, (0, 0))
        _, _, width, height = win32gui.GetClientRect(self.window)
        return x - left, y - top, right - x - width, bottom - y - height

    def test_only_the_title_bar_goes_and_comes_back(self):
        left, bar, right, bottom = self.borders()
        self.assertGreater(bar, left)
        window_frame.remove_title_bar(self.window)
        self.assertEqual(self.borders(), (left, 0, right, bottom))
        window_frame.restore_title_bar(self.window)
        self.assertEqual(self.borders(), (left, bar, right, bottom))

    def test_the_window_keeps_its_size(self):
        window_frame.remove_title_bar(self.window)
        self.restless = True
        win32gui.SetWindowPos(self.window, 0, 120, 130, 640, 420, win32con.SWP_NOZORDER)
        self.assertFalse(self.restless)
        self.assertEqual(win32gui.GetWindowRect(self.window), (120, 130, 760, 550))
        win32gui.SetWindowPos(self.window, 0, 120, 130, 700, 500, win32con.SWP_NOZORDER)
        self.assertEqual(win32gui.GetWindowRect(self.window), (120, 130, 820, 630))


class ButtonTests(unittest.TestCase):
    def test_buttons_of_the_title_bar(self):
        api = Api(Mock(is_first_run=False), Mock(), 'app.py', dict)
        window = api._window = Mock()
        api.minimize()
        window.minimize.assert_called_once_with()
        for state, wanted, other in (('Normal', window.maximize, window.restore), ('Maximized', window.restore, window.maximize)):
            with self.subTest(state):
                window.reset_mock()
                window.native.WindowState = state
                api.toggle_maximized()
                wanted.assert_called_once_with()
                other.assert_not_called()
        api.hide()
        window.hide.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
