import io
import os
import tempfile
import time
import unittest
import urllib.parse
from types import SimpleNamespace
from unittest.mock import Mock, patch

from hub import Hub
from server import Server
from uploads import KEEP_PARTS_SECONDS, clear_old_parts, part_name

KEY = {'Authorization': 'test', 'ShortcutVersion': '1.5'}


class BrokenPiece(io.RawIOBase):
    """Breaks off after its first bytes."""
    def __init__(self):
        self.parts = [b'half']

    def read(self, _size=-1):
        if self.parts:
            return self.parts.pop()
        raise ConnectionError


class UploadTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.hub = Hub()
        self.server = Server(SimpleNamespace(key='test', version='1.7', device_id='abc123', save_path=self.dir.name), Mock(), self.hub)
        self.server._submit_notify = Mock()
        self.client = self.server.app.test_client()

    def call(self, method, data=None, headers=KEY, **query):
        address = '/api/upload?' + urllib.parse.urlencode({'name': 'film.mov', 'size': 10, 'modified': 1, **query})
        return self.client.open(address, method=method, data=data, headers=headers)

    def progress(self, **query):
        return self.call('GET', **query).get_json()['data']

    def files(self):
        return sorted(os.listdir(self.dir.name))

    def read(self, name):
        with open(os.path.join(self.dir.name, name), 'rb') as f:
            return f.read()

    def test_a_file_in_pieces_goes_on_where_it_stopped(self):
        self.assertEqual(self.progress(), {'received': 0, 'finished': False})
        self.assertEqual(self.call('PUT', b'01234', offset=0).status_code, 200)
        self.assertEqual(self.progress(), {'received': 5, 'finished': False})
        self.assertEqual(self.hub.snapshot()['items'], [])
        self.assertEqual(self.call('PUT', b'56789', offset=5, batch=1).status_code, 200)
        self.assertEqual((self.files(), self.read('film.mov')), (['film.mov'], b'0123456789'))
        self.assertEqual(self.progress(), {'received': 0, 'finished': True})
        item = self.hub.snapshot()['items'][0]
        self.assertEqual((item['name'], item['size'], item['media'], item['dir']), ('film.mov', 10, 'video', 'in'))
        self.server._submit_notify.assert_called_once_with(self.server.notifier.show_received, (item,))

    def test_a_piece_out_of_order_changes_nothing(self):
        self.call('PUT', b'01234', offset=0)
        for offset in (0, 3, 6):
            with self.subTest(offset):
                self.assertEqual(self.call('PUT', b'xx', offset=offset).status_code, 409)
        self.assertEqual(self.progress()['received'], 5)

    def test_half_a_piece_is_taken_back(self):
        part = part_name('film.mov', 10, '1')
        self.call('PUT', b'01234', offset=0)
        with self.assertRaises(ConnectionError):
            self.server.uploads.append(self.dir.name, part, 'film.mov', 10, 5, BrokenPiece())
        self.assertEqual(self.progress()['received'], 5)

    def test_same_name_never_overwrites(self):
        for modified, data in ((1, b'0123456789'), (1, b'0123456789'), (2, b'9876543210')):
            self.assertEqual(self.call('PUT', data, offset=0, modified=modified).status_code, 200)
        self.assertEqual(self.files(), ['film (1).mov', 'film (2).mov', 'film.mov'])
        self.assertEqual(self.read('film (2).mov'), b'9876543210')

    def test_empty_file_arrives(self):
        self.assertEqual(self.call('PUT', b'', name='empty.txt', size=0, offset=0).status_code, 200)
        self.assertEqual(self.files(), ['empty.txt'])

    def test_wrong_requests_leave_no_file(self):
        self.assertEqual(self.call('PUT', b'0123', offset=0, headers={}).status_code, 401)
        self.assertEqual(self.call('PUT', b'0123', size='x', offset=0).status_code, 400)
        self.assertEqual(self.call('PUT', b'0123', size=-1, offset=0).status_code, 400)
        self.assertEqual(self.call('PUT', b'0123', offset=-4).status_code, 400)
        self.assertEqual(self.call('PUT', b'0123').status_code, 400)
        self.assertEqual(self.call('PUT', b'01234567890', offset=0).status_code, 400)
        with patch('server.shutil.disk_usage', return_value=SimpleNamespace(free=9)):
            self.assertEqual(self.call('PUT', b'0123', offset=0).status_code, 507)
        self.assertEqual(self.files(), [])

    def test_name_cannot_leave_the_folder(self):
        self.call('PUT', b'0123456789', name='../../evil.txt', offset=0)
        self.assertEqual(len(self.files()), 1)
        self.assertFalse(os.path.exists(os.path.join(self.dir.name, '..', '..', 'evil.txt')))

    def test_stopping_throws_the_beginning_away(self):
        self.call('PUT', b'01234', offset=0)
        self.assertEqual(self.call('DELETE').status_code, 200)
        self.assertEqual(self.files(), [])

    def test_only_old_beginnings_are_cleared(self):
        old, new, other = part_name('a', 1, '1'), part_name('b', 1, '1'), 'my own.part'
        for name in (old, new, other):
            path = os.path.join(self.dir.name, name)
            open(path, 'wb').close()
            if name != new:
                os.utime(path, (time.time() - KEEP_PARTS_SECONDS - 60,) * 2)
        clear_old_parts(self.dir.name)
        self.assertEqual(self.files(), sorted((new, other)))


if __name__ == '__main__':
    unittest.main()
