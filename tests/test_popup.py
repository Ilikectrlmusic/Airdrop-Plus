import json
import unittest
from unittest.mock import Mock, patch

import win32con

from hub import Hub
from notifier import BasicNotifier
from popup import MAX_PICTURES, MAX_TEXT_CHARS, Popup, _corner


class PopupTests(unittest.TestCase):
    def setUp(self):
        self.hub = Hub()
        self.popup = Popup(self.hub)
        self.popup._spoken = Mock()
        read_aloud = patch('popup.is_screen_reader_on', return_value=False)
        self.read_aloud = read_aloud.start()
        self.addCleanup(read_aloud.stop)

    def file(self, name, kind='file', size=10):
        return self.hub.add('in', kind, name, path=f'C:\\Users\\me\\Downloads\\{name}', size=size)

    def shown(self, *items):
        self.popup.show_received(items)
        return self.popup._card

    def test_text_can_be_copied_and_a_plain_address_opened(self):
        self.hub.seen('iPhone')
        item = self.hub.add('in', 'text', '', text='x' * 5000)
        card = self.shown(item)
        self.assertEqual((card['kind'], card['ids'], card['phone'], card['link']), ('text', [item['id']], 'iPhone', ''))
        self.assertEqual(len(card['text']), MAX_TEXT_CHARS)
        for text, only in ((' https://a.b/c ', True), ('Look: https://a.b/c.', False)):
            card = self.shown(self.hub.add('in', 'text', '', text=text))
            self.assertEqual((card['link'], card['only_link']), ('https://a.b/c', only))

    def test_files_offer_what_is_safe(self):
        card = self.shown(self.file('bill.pdf'))
        self.assertEqual((card['name'], card['folder'], card['openable']), ('bill.pdf', 'Downloads', True))
        for name in ('setup.exe', 'songs.m3u', 'LIVE.ASX'):
            self.assertFalse(self.shown(self.file(name))['openable'], name)

        photos = [self.file(f'{n}.jpg', 'image') for n in range(5)]
        card = self.shown(*photos)
        self.assertEqual((card['photos'], card['openable'], card['size']), (True, False, 50))
        self.assertEqual(card['images'], [photo['id'] for photo in photos[-MAX_PICTURES:]])
        self.assertFalse(self.shown(*photos, self.file('notes.txt'))['photos'])

    def test_receiving_never_covers_the_result(self):
        with patch('popup.threading.Timer') as timer:
            self.popup.show_future_files('C:\\', ['a.mov', 'b.mov'], to_mobile=False)
        show_receiving = lambda: timer.call_args.args[1](*timer.call_args.args[2])
        self.hub.begin_incoming(2)
        show_receiving()
        self.assertEqual((self.popup._card['kind'], self.popup._card['total']), ('receiving', 2))
        self.hub.stop_incoming()
        self.shown(self.file('b.mov'))
        show_receiving()
        self.assertEqual(self.popup._card['kind'], 'files')

    def test_screen_readers_get_the_notifications_they_can_read(self):
        items = (self.file('bill.pdf'),)
        self.read_aloud.return_value = True
        self.popup.notify('Title', 'words')
        self.popup.show_received(items)
        self.popup.show_future_files('C:\\', ['a.mov'], to_mobile=False)
        self.assertEqual([(name, args) for name, args, _ in self.popup._spoken.mock_calls], [
            ('notify', ('Title', 'words')), ('show_received', (items,)), ('show_future_files', ('C:\\', ['a.mov']))])
        self.assertIsNone(self.popup._card)

        self.read_aloud.return_value = False
        self.popup.notify('Title', 'words')
        self.assertEqual(self.popup._card['title'], 'Title')

    def test_window(self):
        self.popup._window = Mock()
        self.popup._window.native.Handle.ToInt32.return_value = 42
        run_js = self.popup._window.run_js
        with patch('popup.win32gui') as gui, patch('popup.ctypes.windll') as windll, \
                patch('popup._is_full_screen', return_value=False) as full_screen, \
                patch('popup._corner', return_value=(1920, 1040)):
            windll.user32.GetDpiForWindow.return_value = 144

            self.popup.notify('First', 'too early')
            run_js.assert_not_called()
            self.popup._on_loaded()
            sent = run_js.call_args.args[0]
            self.assertEqual(json.loads(sent.removeprefix('showCard(').removesuffix(')'))['title'], 'First')
            self.assertEqual(gui.SetWindowPos.call_args.args[2:6], (1920 - 606, 1040 - 180, 606, 180))

            self.popup.notify('Second', '')
            self.popup.hide_card(1)
            self.assertNotIn(((42, win32con.SW_HIDE),), gui.ShowWindow.call_args_list)
            self.popup.hide_card(2)
            gui.ShowWindow.assert_called_with(42, win32con.SW_HIDE)

            self.popup.notify('Third', 'just before a film')
            run_js.reset_mock()
            gui.ShowWindow.reset_mock()
            full_screen.return_value = True
            self.popup.notify('Fourth', 'during the film')
            run_js.assert_not_called()
            self.popup.hide_card(3)
            gui.ShowWindow.assert_called_with(42, win32con.SW_HIDE)

    def test_a_copy_gives_the_focus_back(self):
        self.popup._window, self.popup._api, self.popup._front = Mock(), Mock(), 7
        self.popup._window.native.Handle.ToInt32.return_value = 42
        with patch('popup.win32gui') as gui:
            gui.error = LookupError
            gui.GetForegroundWindow.return_value = 42
            self.assertEqual(self.popup.copy_item('a', 'b'), self.popup._api.copy_item.return_value)
            self.popup._api.copy_item.assert_called_once_with('a', 'b')
            gui.SetForegroundWindow.assert_called_once_with(7)
            # Something else is in front by now, like the file that was just opened.
            gui.GetForegroundWindow.return_value = 9
            self.popup.copy_item('a')
            gui.SetForegroundWindow.assert_called_once()

    def test_card_sits_above_a_dock(self):
        dock, closed = 2, 5
        windows = {1: (0, 0, 1920, 1080), dock: (1590, 1033, 1921, 1088), 3: (0, 1000, 400, 1080), 4: (1500, 960, 1900, 1080)}

        def work_area(_, __, area, ___):
            area._obj.right, area._obj.bottom = 1920, 1080

        with patch('popup.win32gui') as gui, patch('popup.ctypes.windll') as windll:
            windll.user32.SystemParametersInfoW = work_area
            gui.error = LookupError
            gui.GetWindowRect = windows.__getitem__
            gui.GetWindowLong.return_value = win32con.WS_EX_TOPMOST
            gui.EnumWindows = lambda look, _: [look(handle, None) for handle in (*windows, closed)]
            # Not above a full screen window, a dock at the other side of the screen, or the card itself.
            self.assertEqual(_corner(own_handle=4, width=404), (1920, 1033))


class NativeTests(unittest.TestCase):
    def test_words(self):
        hub = Hub()
        file = hub.add('in', 'file', 'a.pdf', path='C:\\a.pdf')
        text = hub.add('in', 'text', '', text='hello')
        with patch.object(BasicNotifier, 'notify') as notify:
            for items in ((file,), (file, file), (text,)):
                BasicNotifier().show_received(items)
        self.assertEqual([call.args for call in notify.call_args_list],
                         [('File received', 'a.pdf'), ('2 files received', 'a.pdf, a.pdf'), ('Text received', 'hello')])


if __name__ == '__main__':
    unittest.main()
