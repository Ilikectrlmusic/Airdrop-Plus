import configparser
import os
import re
import secrets
import string
import sys
import threading
import winreg

# Shipped in config.ini and in the public Shortcut, so it protects nothing.
DEFAULT_KEY = '123456'
# No 0/o, 1/l/i: people retype this on a phone.
KEY_ALPHABET = 'abcdefghjkmnpqrstuvwxyz23456789'
KEY_LENGTH = 8
# 'system' follows Windows.
THEMES = ('system', 'light', 'dark')
# Where Windows notes the folder of AirDrop Plus, the app this one grew from.
OLD_APP = (winreg.HKEY_LOCAL_MACHINE,
           r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{9D2C8B7E-6F5B-4F80-B5ED-790A4D56FBA9}_is1')


def old_settings() -> dict[str, str]:
    """What to take over from AirDrop Plus on this PC, so a phone that was set up with it stays connected."""
    old = configparser.ConfigParser(interpolation=None)
    try:
        with winreg.OpenKey(*OLD_APP) as entry:
            folder = winreg.QueryValueEx(entry, 'InstallLocation')[0]
        old.read([os.path.join(folder, inner, 'config', 'config.ini') for inner in ('', '_internal')], encoding='utf-8')
        found = {name: value.strip() for name, value in old['config'].items() if '\n' not in value}
    except (OSError, KeyError, UnicodeDecodeError, configparser.Error):
        return {}
    port, key = found.get('port', ''), found.get('key', '')
    has_own_key = key not in ('', DEFAULT_KEY)  # everybody knows the other one, so that phone has to pair again
    good = {
        'key': has_own_key,
        'device_id': has_own_key and Config.is_valid_device_id(found.get('device_id', '').lower()),
        'port': port.isdecimal() and 0 < int(port) < 65536,
        'save_path': os.path.isdir(found.get('save_path', '')),
        'auto_start': found.get('auto_start') in ('0', '1'),
        'startup_notify': found.get('startup_notify') in ('0', '1'),
    }
    return {name: found[name] for name, is_good in good.items() if is_good}


def own_copy(shipped_path: str) -> str:
    """Path of this PC's settings, made from the shipped ones at the first start.

    The installed app keeps them outside its own folder, so an update never resets the key or the device code.
    """
    installed = getattr(sys, 'frozen', False)
    if installed:
        path = os.path.join(os.environ['APPDATA'], 'AirDrop', 'config.ini')
    else:
        path = os.path.join(os.path.dirname(shipped_path), 'config.local.ini')
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(shipped_path, encoding='utf-8') as shipped, open(path, 'w', encoding='utf-8') as own:
            own.write(Config.with_updates(shipped.read(), old_settings() if installed else {}))
    return path


class Config:
    def __init__(self, config_path, shipped_path=None):
        self._write_lock = threading.Lock()
        self.config = configparser.ConfigParser(interpolation=None)
        self.config.read(config_path, encoding='utf-8')
        shipped = configparser.ConfigParser(interpolation=None)
        shipped.read(shipped_path or config_path, encoding='utf-8')
        # The PC's own copy still names the version it was made with.
        self.version = shipped.get('info', 'version')

        self.config_path = config_path
        self.key = self.config.get('config', 'key')
        self.save_path = self.config.get('config', 'save_path')
        if self.save_path == '' or self.save_path is None:
            self.save_path = os.path.join(os.path.expanduser('~'), 'Downloads')

        self.port = int(self.config.get('config', 'port'))
        self.basic_notifier = False if self.config.get('config', 'basic_notifier')=='0' else True
        self.startup_notify = self.config.get('config', 'startup_notify', fallback='1').strip() != '0'
        self.show_icon = self.config.get('config', 'show_icon', fallback='1').strip() != '0'

        self.auto_start = self.config.get('config', 'auto_start', fallback='1').strip() != '0'
        theme = self.config.get('config', 'theme', fallback='').strip().lower()
        self.theme = theme if theme in THEMES else THEMES[0]
        self.phone_name = self.config.get('config', 'phone_name', fallback='').strip()
        self.device_id = self.config.get('config', 'device_id', fallback='').strip().lower()
        self.is_first_run = not self.is_valid_device_id(self.device_id)
        if self.is_first_run:
            self._make_identity()

    def _make_identity(self) -> None:
        """This PC's own device code and key, saved together: with only the first, the public key would stay."""
        self.device_id = self._new_device_id()
        if self.key == DEFAULT_KEY:
            self.key = self.new_key()
        try:
            self._persist_config_updates({'device_id': self.device_id, 'key': self.key})
        except PermissionError:
            # If config.ini is read-only, keep running with them in memory.
            pass

    @staticmethod
    def new_key() -> str:
        return ''.join(secrets.choice(KEY_ALPHABET) for _ in range(KEY_LENGTH))

    def remember_phone(self, name: str):
        if name == self.phone_name:
            return
        self.phone_name = name
        try:
            self._persist_config_key('phone_name', name)
        except PermissionError:
            # Read-only install folder: the pairing screen shows again after a restart.
            pass

    @staticmethod
    def is_valid_device_id(value: str) -> bool:
        return bool(re.fullmatch(r'[a-z0-9]{6}', value))

    @staticmethod
    def _new_device_id() -> str:
        alphabet = string.ascii_lowercase + string.digits
        return ''.join(secrets.choice(alphabet) for _ in range(6))

    def set_auto_start(self, enabled: bool):
        normalized = bool(enabled)
        self._persist_config_key('auto_start', '1' if normalized else '0')
        self.auto_start = normalized

    def set_startup_notify(self, enabled: bool):
        normalized = bool(enabled)
        self._persist_config_key('startup_notify', '1' if normalized else '0')
        self.startup_notify = normalized

    def set_theme(self, theme: str):
        if theme not in THEMES:
            raise ValueError(f'unknown theme {theme}')
        self._persist_config_key('theme', theme)
        self.theme = theme

    def set_key(self, key: str):
        normalized = (key or '').strip()
        if normalized == '':
            raise ValueError('key cannot be empty')
        self._persist_config_key('key', normalized)
        self.key = normalized

    def set_port(self, port: int):
        value = int(port)
        if value < 1 or value > 65535:
            raise ValueError('port must be in range 1-65535')
        self._persist_config_key('port', str(value))
        self.port = value

    def set_save_path(self, path: str):
        default_path = os.path.join(os.path.expanduser('~'), 'Downloads')
        normalized = (path or '').strip()
        if normalized == '' or os.path.normcase(normalized) == os.path.normcase(default_path):
            self._persist_config_key('save_path', '')
            self.save_path = default_path
            return
        self._persist_config_key('save_path', normalized)
        self.save_path = normalized

    def save_settings(
        self,
        key: str,
        port: int,
        save_path: str | None,
        auto_start: bool,
        startup_notify: bool | None = None,
        persist_device_id: bool = False,
    ):
        normalized_key = (key or '').strip()
        if normalized_key == '':
            raise ValueError('key cannot be empty')

        normalized_port = int(port)
        if normalized_port < 1 or normalized_port > 65535:
            raise ValueError('port must be in range 1-65535')

        normalized_auto_start = bool(auto_start)
        normalized_startup_notify = self.startup_notify if startup_notify is None else bool(startup_notify)

        updates = {
            'key': normalized_key,
            'port': str(normalized_port),
            'auto_start': '1' if normalized_auto_start else '0',
            'startup_notify': '1' if normalized_startup_notify else '0',
        }
        # None keeps the stored folder, which may be on a drive that is unplugged right now.
        final_save_path = self.save_path
        if save_path is not None:
            default_path = os.path.join(os.path.expanduser('~'), 'Downloads')
            normalized_path = save_path.strip()
            is_default = normalized_path == '' or os.path.normcase(normalized_path) == os.path.normcase(default_path)
            final_save_path = default_path if is_default else normalized_path
            updates['save_path'] = '' if is_default else normalized_path
        if persist_device_id:
            updates['device_id'] = self.device_id
        self._persist_config_updates(updates)
        self.key = normalized_key
        self.port = normalized_port
        self.save_path = final_save_path
        self.auto_start = normalized_auto_start
        self.startup_notify = normalized_startup_notify

    def _persist_config_key(self, key: str, value: str):
        self._persist_config_updates({key: value})

    def _persist_config_updates(self, updates: dict[str, str]):
        if not updates:
            return

        with self._write_lock:
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    content = f.read()
            except FileNotFoundError:
                content = ''
            self._write_config_content(self.with_updates(content, updates))
        if not self.config.has_section('config'):
            self.config.add_section('config')
        for update_key, update_value in updates.items():
            self.config.set('config', update_key, update_value)

    @staticmethod
    def with_updates(content: str, updates: dict[str, str]) -> str:
        newline = '\r\n' if '\r\n' in content else '\n'
        lines = content.splitlines()
        in_config_section = False
        config_section_found = False
        key_written = {update_key: False for update_key in updates}
        key_patterns = {
            update_key: re.compile(rf'^\s*{re.escape(update_key)}\s*=', re.IGNORECASE)
            for update_key in updates
        }
        out_lines = []

        for line in lines:
            stripped = line.strip()
            if stripped.startswith('[') and stripped.endswith(']'):
                if in_config_section:
                    for update_key, update_value in updates.items():
                        if not key_written[update_key]:
                            out_lines.append(f'{update_key} = {update_value}')
                            key_written[update_key] = True
                in_config_section = stripped.lower() == '[config]'
                if in_config_section:
                    config_section_found = True
                out_lines.append(line)
                continue

            if in_config_section:
                replaced = False
                for update_key, key_pattern in key_patterns.items():
                    if key_pattern.match(line):
                        if not key_written[update_key]:
                            out_lines.append(f'{update_key} = {updates[update_key]}')
                            key_written[update_key] = True
                        replaced = True
                        break
                if replaced:
                    continue
            out_lines.append(line)

        if not config_section_found:
            if out_lines and out_lines[-1].strip() != '':
                out_lines.append('')
            out_lines.append('[config]')
            for update_key, update_value in updates.items():
                out_lines.append(f'{update_key} = {update_value}')
                key_written[update_key] = True
        elif in_config_section:
            for update_key, update_value in updates.items():
                if not key_written[update_key]:
                    out_lines.append(f'{update_key} = {update_value}')
                    key_written[update_key] = True

        if not out_lines:
            out_lines = ['[config]']
            for update_key, update_value in updates.items():
                out_lines.append(f'{update_key} = {update_value}')

        new_content = newline.join(out_lines)
        if out_lines and content.endswith(('\n', '\r\n')):
            new_content += newline
        return new_content

    def _write_config_content(self, new_content: str):
        # Written next to the file and swapped in, so a power cut never leaves half a file behind.
        draft = self.config_path + '.new'
        with open(draft, 'w', encoding='utf-8', newline='') as f:
            f.write(new_content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(draft, self.config_path)
