import os
import sys
import tempfile
import unittest
import uuid
import winreg
from unittest.mock import patch

from config import DEFAULT_KEY, Config, own_copy
from startup import VALUE_NAME, repair_startup
from utils import is_first_copy

SHIPPED = '[config]\nkey = 123456\nsave_path =\nport = 53843\nbasic_notifier = 0\ndevice_id =\n\n[info]\nversion = {}\n'


class InstalledAppTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.appdata = os.path.join(folder.name, 'Roaming')
        self.shipped = os.path.join(folder.name, 'config.ini')
        for patcher in (patch.object(sys, 'frozen', True, create=True), patch.dict(os.environ, APPDATA=self.appdata)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def start(self, version='1.7'):
        with open(self.shipped, 'w', encoding='utf-8') as f:
            f.write(SHIPPED.format(version))
        return Config(own_copy(self.shipped), self.shipped)

    def test_an_update_keeps_the_pairing_and_shows_the_new_version(self):
        first = self.start('1.7')
        first.remember_phone('iPhone')
        updated = self.start('1.8')
        self.assertEqual((updated.key, updated.device_id, updated.phone_name), (first.key, first.device_id, 'iPhone'))
        self.assertNotEqual(updated.key, DEFAULT_KEY)
        self.assertEqual((first.is_first_run, updated.is_first_run), (True, False))
        self.assertEqual(updated.version, '1.8')

    def test_first_start_saves_device_code_and_key_in_one_go(self):
        # With only the device code saved, the next start would take the public key for the user's own.
        with patch('config.os.replace', side_effect=os.replace) as save:
            first = self.start()
        save.assert_called_once()
        again = self.start()
        self.assertEqual((again.device_id, again.key), (first.device_id, first.key))

    def test_an_interrupted_save_keeps_the_old_settings(self):
        config = self.start()
        with patch('config.os.replace', side_effect=OSError('power cut')), self.assertRaises(OSError):
            config.remember_phone('iPhone')
        self.assertEqual(self.start().device_id, config.device_id)

    def test_startup_entry_follows_the_setting(self):
        with patch('startup.set_startup_enabled') as write:
            repair_startup(True)
            write.assert_called_once_with(True)
            with patch.object(sys, 'frozen', False):
                repair_startup(True)
            write.assert_called_once()

    def test_startup_works_on_a_fresh_windows_account(self):
        key = f'Software\\AirDrop-test-{uuid.uuid4()}'
        with patch('startup.RUN_KEY', key):
            repair_startup(True)
        self.addCleanup(winreg.DeleteKey, winreg.HKEY_CURRENT_USER, key)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as made:
            self.assertIn(sys.executable, winreg.QueryValueEx(made, VALUE_NAME)[0])

    def test_only_one_copy_runs(self):
        name = f'AirDrop-test-{uuid.uuid4()}'
        self.assertTrue(is_first_copy(name))
        self.assertFalse(is_first_copy(name))


if __name__ == '__main__':
    unittest.main()
