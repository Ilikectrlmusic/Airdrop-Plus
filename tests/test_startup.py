import os
import sys
import tempfile
import unittest
import uuid
import winreg
from unittest.mock import patch

from config import DEFAULT_KEY, Config, own_copy
from startup import OLD_VALUE_NAME, VALUE_NAME, repair_startup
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

    def old_app(self, **settings):
        """AirDrop Plus, as its setup file leaves it on a PC."""
        folder, entry = os.path.join(self.appdata, 'AirDrop Plus'), f'Software\\AirDrop-test-{uuid.uuid4()}'
        os.makedirs(os.path.join(folder, '_internal', 'config'))
        with open(os.path.join(folder, '_internal', 'config', 'config.ini'), 'w', encoding='utf-8') as f:
            f.write('; key: 密钥\n[config]\n' + ''.join(f'{name} = {value}\n' for name, value in settings.items()))
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, entry) as key:
            winreg.SetValueEx(key, 'InstallLocation', 0, winreg.REG_SZ, folder + '\\')
        self.addCleanup(winreg.DeleteKey, winreg.HKEY_CURRENT_USER, entry)
        patcher = patch('config.OLD_APP', (winreg.HKEY_CURRENT_USER, entry))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_phone_set_up_with_airdrop_plus_stays_connected(self):
        self.old_app(key='my-old-key', device_id='abc123', port=6000, save_path=self.appdata, auto_start=0)
        first = self.start()
        self.assertEqual((first.key, first.device_id, first.port, first.save_path, first.auto_start, first.is_first_run),
                         ('my-old-key', 'abc123', 6000, self.appdata, False, False))
        first.set_key('changed')
        self.assertEqual(self.start().key, 'changed')  # only taken over once

    def test_the_public_key_and_broken_values_of_airdrop_plus_stay_behind(self):
        self.old_app(key=DEFAULT_KEY, device_id='abc123', port='x', save_path='Q:\\gone', auto_start=1)
        first = self.start()
        self.assertNotIn(first.key, (DEFAULT_KEY, ''))
        self.assertNotEqual(first.device_id, 'abc123')
        self.assertEqual((first.port, first.is_first_run), (53843, True))
        self.assertNotEqual(first.save_path, 'Q:\\gone')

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

    def test_only_one_of_the_two_apps_starts_with_windows(self):
        # Both listen on the same port, so whichever came second would not work.
        path = f'Software\\AirDrop-test-{uuid.uuid4()}'
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as run, patch('startup.RUN_KEY', path):
            self.addCleanup(winreg.DeleteKey, winreg.HKEY_CURRENT_USER, path)
            names = lambda: [winreg.EnumValue(run, i)[0] for i in range(winreg.QueryInfoKey(run)[1])]
            winreg.SetValueEx(run, OLD_VALUE_NAME, 0, winreg.REG_SZ, 'AirDropPlus.exe')
            repair_startup(False)
            self.assertEqual(names(), [OLD_VALUE_NAME])  # not ours to change while this app stays out of it
            repair_startup(True)
            self.assertEqual(names(), [VALUE_NAME])

    def test_only_one_copy_runs(self):
        name = f'AirDrop-test-{uuid.uuid4()}'
        self.assertTrue(is_first_copy(name))
        self.assertFalse(is_first_copy(name))


if __name__ == '__main__':
    unittest.main()
