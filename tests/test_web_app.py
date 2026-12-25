import base64
import configparser
import ctypes
import io
import os
import re
import socket
import ssl
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import DEFAULT, Mock, patch

import win32con
from PIL import Image

from clipboard import ClipboardUtil
from config import DEFAULT_KEY, Config
from desktop_ui import Api
from hub import Hub, find_link, media_of, thumbnail
from preview import windows_preview
from server import Server

KEY = {'Authorization': 'test', 'ShortcutVersion': '1.5'}


class WebAppTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.hub = Hub()
        cfg = SimpleNamespace(key='test', version='1.7', device_id='abc123', save_path=self.dir.name)
        server = self.server = Server(cfg, Mock(), self.hub)
        server._submit_notify = Mock()
        self.client = server.app.test_client()

    def file(self, name, data=b'hello'):
        path = os.path.join(self.dir.name, name)
        with open(path, 'wb') as f:
            f.write(data)
        return path

    def png(self, name='a.png'):
        buf = io.BytesIO()
        Image.new('RGB', (400, 300), 'red').save(buf, 'PNG')
        return self.file(name, buf.getvalue())

    def state(self, query=''):
        return self.client.get('/api/state' + query, headers=KEY).get_json()['data']

    def test_api_needs_key_and_page_does_not(self):
        self.assertEqual(self.client.get('/api/state').status_code, 401)
        self.assertEqual(self.client.post('/api/clipboard').status_code, 401)
        self.assertEqual(self.client.get('/').status_code, 302)

    def test_phone_page_icons_exist(self):
        page = self.client.get('/app').get_data(as_text=True)
        linked = re.findall(r'rel="(?:apple-touch-)?icon" href="([^"]+)"', page)
        self.assertEqual(len(linked), 2)
        for path in [*linked, '/static/touch-icon-clear.png']:
            with self.subTest(path), self.client.get(path) as answer:
                self.assertTrue(answer.mimetype.startswith('image/'), answer.status)

    def test_shortcut_cannot_read_a_path_that_was_not_shared(self):
        secret, shared = self.file('secret.txt'), self.file('shared.txt')
        fetch = lambda p: self.client.post('/file/receive', data={'path': p}, headers=KEY)
        self.assertEqual(fetch(secret).status_code, 403)
        with patch('server.ClipboardUtil') as clip:
            clip.get_text.return_value = (False, None)
            clip.get_files.return_value = (True, [shared])
            self.client.get('/clipboard/receive', headers=KEY)
        with fetch(shared) as ok:
            self.assertEqual((ok.status_code, ok.data), (200, b'hello'))
        self.assertEqual(fetch(secret).status_code, 403)
        self.assertEqual(fetch(os.path.join(self.dir.name, 'x', '..', 'secret.txt')).status_code, 403)

    def test_offer_list_download_lifecycle(self):
        self.assertEqual(self.hub.send_files([self.file('a.bin'), self.dir.name]), (1, 1))
        self.assertEqual(self.hub.snapshot()['items'][0]['status'], 'waiting')
        listed = self.state()
        item = listed['items'][0]
        self.assertNotIn('path', item)
        self.assertEqual(item['status'], 'arrived')
        self.assertNotIn('items', self.state('?rev=' + listed['rev']))
        with self.client.get('/dl/' + item['id']) as r:
            self.assertEqual(r.data, b'hello')
            self.assertIn('attachment', r.headers['Content-Disposition'])
        self.assertEqual(self.hub.get(item['id'])['status'], 'saved')
        self.hub.remove(item['id'])
        self.assertEqual(self.client.get('/dl/' + item['id']).status_code, 404)

    def test_save_page_starts_the_download(self):
        self.hub.send_files([self.file("Tom & 'Eve'.mov")])
        item = self.state()['items'][0]
        page = self.client.get(f"/get/{item['id']}")
        self.assertIn(f"url=/dl/{item['id']}", page.text)
        self.assertIn('Tom &amp; &#39;Eve&#39;.mov', page.text)
        self.assertEqual(self.hub.get(item['id'])['status'], 'arrived')  # not saved before the download begins
        self.assertEqual(self.client.get('/get/unknown').status_code, 404)

    def test_phone_learns_both_addresses_of_the_pc(self):
        first = self.state()
        self.assertEqual(first['hosts'], ['127.0.0.1', 'abc123.local'])
        self.assertEqual(self.state(f"?rev={first['rev']}")['hosts'], first['hosts'])

    def test_phone_keeps_the_page_until_the_app_changes(self):
        """Out of reach of the PC there is nobody to load it from, and iOS would show a blank screen."""
        page = self.client.get('/app')
        parts = re.findall(r'(?:href|src)="(/web/[^"]+)"', page.text)
        self.assertEqual(len(parts), 3)
        build = self.state()['build']
        for path, answer in [('/app', page), *((part, self.client.get(part)) for part in parts)]:
            with self.subTest(path), answer:
                self.assertEqual(answer.status_code, 200)
                self.assertGreaterEqual(answer.cache_control.max_age, 180 * 24 * 3600)
                self.assertFalse(answer.cache_control.no_cache)
                self.assertTrue(path == '/app' or path.startswith(f'/web/{build}/'))
        self.assertEqual(self.state(f"?rev={self.state()['rev']}")['build'], build)

    def test_phone_page_loads_no_video_before_a_tap(self):
        """Safari counts a video as part of the page. The home screen stays black until the PC sends it, for seconds."""
        opening, tap = Path('web/js/awake.js').read_text(encoding='utf-8').split('export const prepareAwake')
        self.assertNotIn('.src', opening)
        self.assertIn('.src', tap)

    def test_an_older_page_still_finds_its_parts_but_does_not_keep_them(self):
        for path in ('/web/0123abcd/js/mobile.js', '/web/css/base.css'):
            with self.subTest(path), self.client.get(path) as answer:
                self.assertEqual((answer.status_code, answer.cache_control.max_age), (200, 0))

    def test_received_items_are_not_downloadable(self):
        item = self.hub.add('in', 'file', 'a.bin', path=self.file('a.bin'))
        self.assertEqual(self.client.get('/dl/' + item['id']).status_code, 404)

    def test_only_raster_images_render_inline(self):
        self.hub.send_files([self.png(), self.file('x.svg', b'<svg/>'), self.file('x.html', b'<b>')])
        for item in self.state()['items']:
            with self.client.get(f"/dl/{item['id']}?inline=1") as r:
                attached = 'attachment' in r.headers['Content-Disposition']
                self.assertEqual(attached, not item['name'].endswith('.png'), item['name'])
                self.assertEqual(r.headers['X-Content-Type-Options'], 'nosniff')

    def test_video_and_sound_play_in_pieces(self):
        for name, mime in {'a.MOV': 'video/quicktime', 'b.mp4': 'video/mp4', 'c.mp3': 'audio/mpeg'}.items():
            self.hub.send_files([self.file(name, b'0123456789')])
            item = next(i for i in self.state()['items'] if i['name'] == name)
            with self.client.get(f"/dl/{item['id']}?inline=1", headers={'Range': 'bytes=2-5'}) as r:
                self.assertEqual((r.status_code, r.data, r.mimetype), (206, b'2345', mime))
                self.assertNotIn('attachment', r.headers['Content-Disposition'])

    def test_thumbnail_is_small_jpeg(self):
        self.hub.send_files([self.png()])
        r = self.client.get(f"/dl/{self.state()['items'][0]['id']}/thumb")
        self.assertEqual(max(Image.open(io.BytesIO(r.data)).size), 160)

    def test_large_preview_is_larger(self):
        self.hub.send_files([self.png()])
        r = self.client.get(f"/dl/{self.state()['items'][0]['id']}/thumb?large=1")
        self.assertEqual(Image.open(io.BytesIO(r.data)).size, (400, 300))

    def test_media_is_known_by_name(self):
        for name, media in {'a.MOV': 'video', 'b.mkv': 'video', 'c.heic': 'image', 'd.dng': 'image', 'e.mp3': 'audio',
                            'f.pdf': 'document', 'g.ipa': '', 'h.hcl': '', 'i.lnk': '', 'no ending': ''}.items():
            with self.subTest(name):
                self.assertEqual(media_of(name), media)

    def test_windows_draws_what_pillow_cannot_and_only_for_media(self):
        drawn = Image.new('RGB', (160, 90), 'blue')
        with patch('hub.windows_preview', return_value=drawn) as draw:
            self.assertTrue(thumbnail(self.file('film.mov')))
            self.assertIsNone(thumbnail(self.file('shortcut.lnk')))
            self.assertTrue(thumbnail(self.png('own.png')))
            self.assertEqual(draw.call_count, 1)

    def test_a_file_without_a_preview_is_no_error(self):
        self.assertIsNone(windows_preview(self.file('broken.mov', b'no film'), 160))
        self.assertIsNone(windows_preview(os.path.join(self.dir.name, 'missing.mov'), 160))

    def test_web_upload_keeps_text_files_as_files(self):
        self.client.post('/file/send/list', data={'file_list': 'n.csv'}, headers=KEY)
        self.assertEqual(self.hub.snapshot()['incoming'], {'total': 1, 'done': 0, 'part': 0.0})
        r = self.client.post('/file/send', headers=KEY, data={'as_file': '1', 'file': (io.BytesIO(b'a,b'), 'n.csv')})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(os.path.exists(os.path.join(self.dir.name, 'n.csv')))
        snap = self.hub.snapshot()
        self.assertIsNone(snap['incoming'])
        self.assertEqual((snap['items'][0]['dir'], snap['items'][0]['name']), ('in', 'n.csv'))
        self.assertTrue(snap['phone']['online'])

    def upload(self, name, data, **form):
        return self.client.post('/file/send', headers=KEY, content_type='multipart/form-data',
                                data={'file': (io.BytesIO(data), name), **form}).status_code

    def test_every_type_from_the_web_app_is_saved_byte_for_byte(self):
        for name in ('a.jpg', 'b.HEIC', 'c.mov', 'd.pdf', 'e.docx', 'f.zip', 'g.exe', 'notes.txt', 'data.csv',
                     'page.html', 'noextension', 'archive.tar.gz', 'रसीद 😀.png', 'empty.bin'):
            data = b'' if name == 'empty.bin' else f'content of {name}'.encode()
            with self.subTest(name), patch('server.ClipboardUtil') as clip:
                self.assertEqual(self.upload(name, data, as_file='1'), 200)
                clip.set_text.assert_not_called()
                with open(os.path.join(self.dir.name, name), 'rb') as f:
                    self.assertEqual(f.read(), data)

    def test_shortcut_text_goes_to_the_clipboard_but_documents_are_saved(self):
        for name, saved in (('Text.txt', False), ('Text', False), ('data.csv', True), ('a.json', True), ('b.md', True)):
            with self.subTest(name), patch('server.ClipboardUtil') as clip:
                clip.set_text.return_value = (True, None)
                self.assertEqual(self.upload(name, b'hello, world'), 200)
                self.assertEqual(clip.set_text.called, not saved)
                self.assertEqual(os.path.isfile(os.path.join(self.dir.name, name)), saved)

    def test_text_survives_in_any_common_encoding(self):
        for text, encoding in (('café à la crème', 'utf-8'), ('café à la crème', 'cp1252'), ('नमस्ते ' * 900, 'utf-8'),
                               ('plain', 'utf-16')):
            with self.subTest(encoding=encoding, text=text[:8]), patch('server.ClipboardUtil') as clip:
                clip.set_text.return_value = (True, None)
                self.assertEqual(self.upload('Text.txt', text.encode(encoding)), 200)
                clip.set_text.assert_called_once_with(text.strip())

    def test_binary_without_an_extension_is_saved_not_pasted(self):
        for name, data in (('scan', bytes(range(256)) * 40), ('tiny', b'\x01\x4e\x00\x4f')):
            with self.subTest(name), patch('server.ClipboardUtil') as clip:
                self.upload(name, data)
                clip.set_text.assert_not_called()
                self.assertTrue(os.path.isfile(os.path.join(self.dir.name, name)))

    def test_large_upload_needs_the_key_before_the_body(self):
        listener = self.server.listen('127.0.0.1', 0)
        self.addCleanup(listener.close)
        threading.Thread(target=listener.run, daemon=True).start()

        def answer(key, framing, address='/file/send'):
            with socket.create_connection(('127.0.0.1', listener.effective_port), timeout=0.5) as conn:
                conn.sendall(f'POST {address} HTTP/1.1\r\nHost: x\r\nAuthorization: {key}\r\n{framing}\r\n\r\n'.encode())
                try:
                    return conn.recv(200).split(b'\r\n')[0]
                except TimeoutError:
                    return b'waiting for the body'

        for framing in ('Content-Length: 50000000000', 'Transfer-Encoding: chunked'):
            with self.subTest(framing):
                self.assertIn(b'400', answer('wrong', framing))
                self.assertEqual(answer('test', framing), b'waiting for the body')
                self.assertIn(b'400', answer('', framing, '/shortcut?k=wrong'))
                self.assertIn(b'400', answer('', framing, '/file/send?k=test'))
                self.assertEqual(answer('', framing, '/shortcut?k=test'), b'waiting for the body')

    def test_progress_follows_the_bytes_of_an_upload(self):
        listener = self.server.listen('127.0.0.1', 0)
        self.addCleanup(listener.close)
        threading.Thread(target=listener.run, daemon=True).start()
        self.client.post('/file/send/list', data={'file_list': 'a.mov\nb.mov'}, headers=KEY)

        def start_upload(key, length, data):
            conn = socket.create_connection(('127.0.0.1', listener.effective_port), timeout=5)
            self.addCleanup(conn.close)
            conn.sendall(f'POST /file/send HTTP/1.1\r\nHost: x\r\nAuthorization: {key}\r\n'
                         f'Content-Length: {length}\r\n\r\n'.encode() + data)
            return conn

        start_upload('test', 1000, b'x' * 250)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not self.hub.snapshot()['incoming']['part']:
            time.sleep(0.01)
        self.assertEqual(self.hub.snapshot()['incoming'], {'total': 2, 'done': 0, 'part': 0.25})

        # The next file starts from zero, and uploads without the key do not count.
        self.hub.step_incoming()
        self.assertIn(b'401', start_upload('wrong', 3, b'abc').recv(200).split(b'\r\n')[0])
        self.assertEqual(self.hub.snapshot()['incoming'], {'total': 2, 'done': 1, 'part': 0.0})

    def test_a_port_in_use_is_reported(self):
        with socket.socket() as taken:
            taken.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            taken.bind(('127.0.0.1', 0))
            taken.listen()
            with self.assertRaises(OSError):
                self.server.listen('127.0.0.1', taken.getsockname()[1])

    def test_received_program_is_marked_as_coming_from_another_device(self):
        self.assertEqual(self.upload('photo\u202egpj.exe', b'MZ'), 200)
        self.assertEqual(self.upload('photo.jpg', b'\xff\xd8'), 200)
        with open(os.path.join(self.dir.name, 'photogpj.exe:Zone.Identifier'), encoding='ascii') as f:
            self.assertIn('ZoneId=3', f.read())
        self.assertFalse(os.path.exists(os.path.join(self.dir.name, 'photo.jpg:Zone.Identifier')))

    def test_copied_folder_and_images_copied_in_the_same_second(self):
        with patch('clipboard.ImageGrab.grabclipboard', return_value=[self.dir.name]):
            self.assertFalse(ClipboardUtil.get_img_base64()[0])
        clip = Mock(get_text=lambda: (False, ''), get_files=lambda: (False, []))
        with patch('hub.CLIPBOARD_DIR', self.dir.name):
            for data in (b'one', b'two'):
                clip.get_img_base64 = lambda data=data: (True, base64.b64encode(data).decode())
                self.assertTrue(self.hub.send_clipboard(clip))
        contents = [Path(i['path']).read_bytes() for i in self.hub.snapshot()['items']]
        self.assertEqual(contents, [b'two', b'one'])

    def notified(self):
        """What the last notification was about."""
        notify, items = self.server._submit_notify.call_args.args
        self.assertIs(notify, self.server.notifier.show_received)
        return [item['name'] or item['text'] for item in items]

    def test_notification_names_exactly_what_arrived(self):
        def send(*names, stop_after=None):
            announced = '\n'.join(names)
            self.client.post('/file/send/list', data={'file_list': announced}, headers=KEY)
            for name in names[:stop_after]:
                form = {'file': (io.BytesIO(b'hello'), name), 'as_file': '1'}
                last = {'notify_content': announced} if name == names[-1] else {}
                self.client.post('/file/send', data={**form, **last}, headers=KEY)

        send('one.txt', 'two.txt', stop_after=1)
        send('two.txt', 'three.txt')
        self.assertEqual(self.notified(), ['two.txt', 'three.txt'])
        send('two.txt')
        self.assertEqual(self.notified(), ['two (1).txt'])
        with patch('server.ClipboardUtil.set_text', return_value=(True, None)):
            self.client.post('/clipboard/send', json={'clipboard': 'copied'}, headers=KEY)
            self.assertEqual(self.notified(), ['copied'])
            self.client.post('/file/send', data={'file': (io.BytesIO(b'as a file'), 'Text.txt')}, headers=KEY)
            self.assertEqual(self.notified(), ['as a file'])

    def shortcut(self, name, data=b'hello', key='test'):
        return self.client.post('/shortcut', query_string={'k': key}, data={'file': (io.BytesIO(data), name)})

    def test_shortcut_needs_only_an_address_and_gets_words_to_show(self):
        self.server.config.key = 'a&b+c%41/é'
        for key in ('', 'test'):
            with self.subTest(key=key):
                answer = self.shortcut('a.pdf', key=key)
                self.assertEqual((answer.status_code, answer.mimetype), (401, 'text/plain'))
                self.assertIn('Scan the code', answer.text)
        self.assertEqual(self.client.post('/file/send', query_string={'k': self.server.config.key}).status_code, 401)
        self.assertEqual(os.listdir(self.dir.name), [])
        with patch('server.socket.gethostname', return_value='Desk PC'):
            self.assertEqual(self.shortcut('a.pdf', key=self.server.config.key).text, 'a.pdf is on Desk PC')
            with patch('server.ClipboardUtil.set_text', return_value=(True, None)) as copy:
                self.assertEqual(self.shortcut('Text.txt', key=self.server.config.key).text, 'Text is on Desk PC')
        copy.assert_called_once_with('hello')
        self.assertEqual(os.listdir(self.dir.name), ['a.pdf'])

    def test_https_is_refused_at_once(self):
        # Safari tries https first. Without an answer it waits seconds before it takes http, with an empty screen.
        listener = self.server.listen('127.0.0.1', 0)
        self.addCleanup(listener.close)
        threading.Thread(target=listener.run, daemon=True).start()
        with socket.create_connection(('127.0.0.1', listener.effective_port), timeout=1) as phone, self.assertLogs('airdrop'):
            with self.assertRaisesRegex(ssl.SSLError, 'HANDSHAKE_FAILURE'):
                ssl.create_default_context().wrap_socket(phone, server_hostname='k3x9ab.local')

    def test_phone_page_needs_nothing_that_safari_15_lacks(self):
        for path in Path('web/js').glob('*.js'):
            self.assertNotRegex(path.read_text(encoding='utf-8'), r'signal: AbortSignal\.|\(\?<[!=]', path.name)

    def test_log_says_how_long_the_phone_took_to_open_the_page(self):
        with self.assertLogs('airdrop') as log:
            self.client.get('/api/state?opened=180,3,0,0,5030,5010,0', headers=KEY)
        self.assertIn('drawn after 180 ms', log.output[0])
        self.assertIn('connected after 5030 ms (name 5010 ms)', log.output[0])
        with self.assertNoLogs('airdrop'):
            for made_up in ('', '1,2', '1,2,3,4,5,6,x', '1,2,3,4,5,6,7%0AINFO fake'):
                self.client.get(f'/api/state?opened={made_up}', headers=KEY)

    def test_files_shared_together_make_one_notification(self):
        with patch.object(Server, 'SHORTCUT_PAUSE', 0.3):
            for name in ('one.pdf', 'two.pdf', 'three.pdf'):
                self.shortcut(name)
            self.server._submit_notify.assert_not_called()
            time.sleep(0.6)
            self.assertEqual(self.notified(), ['one.pdf', 'two.pdf', 'three.pdf'])
            self.shortcut('four.pdf')
            time.sleep(0.6)
            self.assertEqual(self.notified(), ['four.pdf'])
        self.assertEqual(self.server._submit_notify.call_count, 2)

    def test_copied_files_can_be_pasted(self):
        paths = [self.file('one.txt'), self.file('रसीद 😀.pdf')]
        with patch.multiple('clipboard', OpenClipboard=DEFAULT, EmptyClipboard=DEFAULT, SetClipboardData=DEFAULT,
                            CloseClipboard=DEFAULT) as clip:
            self.assertEqual(ClipboardUtil.set_files(paths), (True, None))
            self.assertFalse(ClipboardUtil.set_files([])[0])
        (kind, data), = (call.args for call in clip['SetClipboardData'].call_args_list)
        self.assertEqual(kind, win32con.CF_HDROP)

        # Windows reads the list the way it does for a program that pastes.
        allocate, name_of = ctypes.windll.kernel32.GlobalAlloc, ctypes.windll.shell32.DragQueryFileW
        allocate.restype, name_of.argtypes = ctypes.c_void_p, (ctypes.c_void_p, ctypes.c_uint, ctypes.c_wchar_p, ctypes.c_uint)
        memory = allocate(0, ctypes.c_size_t(len(data)))
        self.addCleanup(ctypes.windll.kernel32.GlobalFree, ctypes.c_void_p(memory))
        ctypes.memmove(memory, data, len(data))
        name = ctypes.create_unicode_buffer(300)
        self.assertEqual(name_of(memory, 0xFFFFFFFF, None, 0), len(paths))
        self.assertEqual([name_of(memory, i, name, 300) and name.value for i in range(len(paths))], paths)

    def test_only_a_plain_web_address_opens_in_the_browser(self):
        api = Api(Mock(), self.hub, 'app.py', dict)
        for text, opened in ((' https://example.com/a?b=c#d\n', 'https://example.com/a?b=c#d'), ('HTTP://EXAMPLE.COM', 'HTTP://EXAMPLE.COM'),
                             ('see https://example.com', 'https://example.com'), ('file:///C:/Windows', ''),
                             ('javascript:alert(1)', ''), ('https://a.b/" --flag', 'https://a.b/'), ('https://a.b/"x', 'https://a.b/')):
            with self.subTest(text), patch('desktop_ui.webbrowser.open', return_value=True) as browser:
                self.assertEqual(api.open_item(self.hub.add('in', 'text', '', text=text)['id']), bool(opened))
                self.assertEqual([call.args for call in browser.call_args_list], [(opened,)] if opened else [])

    def test_very_long_name_keeps_its_extension(self):
        self.assertEqual(self.upload('L' * 240 + '.pdf', b'x', as_file='1'), 200)
        self.assertTrue(self.hub.snapshot()['items'][0]['name'].endswith('.pdf'))

    def test_incoming_ends_when_stopped_or_when_the_phone_goes_quiet(self):
        begin = lambda: self.client.post('/file/send/list', data={'file_list': 'a\nb'}, headers=KEY)
        begin()
        self.client.post('/api/upload/stopped', headers=KEY)
        self.assertIsNone(self.hub.snapshot()['incoming'])

        start = time.monotonic()
        for checks_in, still_there, gone in ((False, 100, 130), (True, 10, 20)):
            with self.subTest(checks_in=checks_in), patch('hub.time.monotonic') as clock:
                clock.return_value = start
                begin()
                if checks_in:
                    self.state()
                clock.return_value = start + still_there
                snap = self.hub.snapshot()
                self.assertTrue(snap['incoming'] and snap['phone']['online'])
                clock.return_value = start + gone
                snap = self.hub.snapshot()
                self.assertFalse(snap['incoming'] or snap['phone']['online'])

    def test_a_long_file_is_followed_for_as_long_as_it_grows(self):
        with patch('hub.time.monotonic', return_value=0) as clock:
            self.hub.begin_incoming(1)
            arrived = 0.0
            self.hub.follow_upload(lambda: arrived)
            for minute in range(1, 6):
                clock.return_value, arrived = minute * 60, minute / 10
                self.assertEqual(self.hub.snapshot()['incoming'], {'total': 1, 'done': 0, 'part': arrived})
            clock.return_value += 130
            self.assertIsNone(self.hub.snapshot()['incoming'])

    def test_a_new_transfer_starts_from_zero(self):
        self.hub.begin_incoming(1)
        self.hub.follow_upload(lambda: 0.4)
        self.hub.stop_incoming()
        self.hub.begin_incoming(2)
        self.assertEqual(self.hub.snapshot()['incoming'], {'total': 2, 'done': 0, 'part': 0.0})


class LinkTests(unittest.TestCase):
    def test_the_first_address_in_a_text_is_found(self):
        for text, expected in {
            'https://a.b/c?d=1#e': ('https://a.b/c?d=1#e', True),
            ' HTTP://a.b\n': ('HTTP://a.b', True),
            'www.example.com/x': ('https://www.example.com/x', True),
            'See (https://a.b/c), then https://d.e': ('https://a.b/c', False),
            'https://en.wikipedia.org/wiki/Foo_(bar) is good': ('https://en.wikipedia.org/wiki/Foo_(bar)', False),
            'Meet me at platform 4': ('', False),
            'me@www.example.com': ('', False),
            'www. is short for that': ('', False),
            'javascript:alert(1)': ('', False),
            'file:///C:/Windows': ('', False),
            'http://[broken': ('', False),
            'http://a.b:99999/x': ('', False),
            '\u770b\u770bhttps://a.b': ('https://a.b', False),
            'https://': ('', False),
            '': ('', False),
        }.items():
            self.assertEqual(find_link(text), expected, text)

    def test_only_texts_carry_an_address(self):
        self.assertEqual(Hub().add('in', 'file', 'https://a.b', text='https://a.b')['link'], '')


class KeyTests(unittest.TestCase):
    def load(self, device_id, key):
        text = f'[config]\nkey={key}\nsave_path=\nport=1\nbasic_notifier=0\ndevice_id={device_id}\n[info]\nversion=1\n'
        read = lambda parser, *a, **k: parser.read_string(text)
        with patch.object(configparser.ConfigParser, 'read', autospec=True, side_effect=read), \
                patch.object(Config, '_persist_config_updates'):
            return Config('unused.ini')

    def test_first_run_replaces_public_default_key(self):
        self.assertRegex(self.load('', DEFAULT_KEY).key, r'^[a-z2-9]{8}$')

    def test_existing_setups_keep_their_key(self):
        self.assertEqual(self.load('abc123', DEFAULT_KEY).key, DEFAULT_KEY)
        self.assertEqual(self.load('', 'mine').key, 'mine')

class SettingsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ini = os.path.join(folder.name, 'config.ini')
        with open(self.ini, 'w', encoding='utf8') as f:
            f.write('[config]\nkey=a&b+c%41\nsave_path=Q:\\Unplugged\nport=1000\nbasic_notifier=0\n'
                    'device_id=abc123\n[info]\nversion=1\n')
        self.config, self.hub = Config(self.ini), Hub()
        self.api = Api(self.config, self.hub, 'app.py', lambda: {'ip': '10.0.0.5', 'port': 1000})

    def stored(self, name):
        parser = configparser.ConfigParser(interpolation=None)
        parser.read(self.ini, encoding='utf8')
        return parser['config'][name]

    def test_other_settings_leave_an_unplugged_folder_alone(self):
        self.config.save_path = 'Downloads for now'
        self.assertNotIn('error', self.api.save({'startup_notify': True}))
        self.assertEqual(self.stored('save_path'), 'Q:\\Unplugged')
        self.assertEqual(self.config.save_path, 'Downloads for now')
        self.assertEqual(self.api.save({'save_path': 'Q:\\Nowhere'})['error'], 'folder_missing')

    def test_folder_with_a_percent_sign_survives_a_restart(self):
        folder = os.path.join(os.path.dirname(self.ini), '50% done')
        os.mkdir(folder)
        self.assertNotIn('error', self.api.save({'save_path': folder}))
        self.assertEqual(Config(self.ini).save_path, folder)

    def test_pairing_code_keeps_the_running_port_and_every_key_character(self):
        self.assertTrue(self.api.save({'port': 2000})['restart'])
        with patch('desktop_ui._qr', side_effect=lambda text: text):
            self.assertEqual(self.api.pairing(True)['qr'], 'http://10.0.0.5:1000/app#k=a%26b%2Bc%2541')
            self.assertEqual(self.api.shortcut()['qr'], 'http://abc123.local:1000/app#k=a%26b%2Bc%2541&shortcut')

    def test_theme_is_kept_and_only_a_known_one_is_taken(self):
        self.assertEqual(self.api.boot()['settings']['theme'], 'system')
        with patch('desktop_ui.set_page_theme') as show:
            self.assertEqual(self.api.save({'theme': 'dark'})['settings']['theme'], 'dark')
            self.assertEqual(self.api.save({'theme': 'pink'})['error'], 'save_failed')
            self.api.save({'startup_notify': True})
        self.assertEqual([call.args for call in show.call_args_list], [('dark',)])
        self.assertEqual(Config(self.ini).theme, 'dark')
        self.config._persist_config_key('theme', 'pink')
        self.assertEqual(Config(self.ini).theme, 'system')

    def test_new_key_takes_back_offered_files(self):
        self.hub.send_files([self.ini])
        self.hub.allow_paths([self.ini])
        self.hub.add('in', 'text', '', text='kept')
        self.assertNotIn('error', self.api.new_key())
        self.assertEqual([i['dir'] for i in self.hub.snapshot()['items']], ['in'])
        self.assertFalse(self.hub.is_allowed(self.ini))


if __name__ == '__main__':
    unittest.main()
