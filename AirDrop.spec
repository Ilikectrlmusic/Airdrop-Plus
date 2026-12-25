# -*- mode: python ; coding: utf-8 -*-
import re
from configparser import ConfigParser

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo)

info = ConfigParser(interpolation=None)
info.read('config/config.ini', encoding='utf-8')
version = info.get('info', 'version')
numbers = tuple(int(part) for part in version.split('.'))
# The name Windows shows in Task Manager, in the firewall question and in the list of startup apps.
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=(*numbers, 0, 0, 0)[:4], prodvers=(*numbers, 0, 0, 0)[:4]),
    kids=[
        StringFileInfo([StringTable('040904B0', [
            StringStruct('FileDescription', 'AirDrop'),
            StringStruct('ProductName', 'AirDrop'),
            StringStruct('OriginalFilename', 'AirDrop.exe'),
            StringStruct('FileVersion', version),
            StringStruct('ProductVersion', version),
        ])]),
        VarFileInfo([VarStruct('Translation', [0x0409, 1200])]),
    ],
)

# The licences of the bundled packages have to travel with them.
with open('requirements.txt', encoding='utf-8') as f:
    packages = [re.split('[=<>~]', line)[0] for line in f if line.strip()]
licences = [('LICENSE', '.'), *(item for package in packages for item in copy_metadata(package, recursive=True))]


a = Analysis(
    ['AirDrop.py'],
    pathex=[],
    binaries=[],
    # The webview scripts are the bridge between the window and Python; without them the window stays blank.
    datas=[('config/config.ini', 'config'), ('static', 'static'), ('web', 'web'),
           *collect_data_files('webview', subdir='js'), *licences],
    # zeroconf is compiled, so PyInstaller cannot see what its modules import.
    hiddenimports=['waitress', *collect_submodules('zeroconf')],
    hookspath=['hooks'],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['numpy', 'numpy.typing', 'numpy._core', 'numpy.linalg', 'numpy.random', 'numpy.f2py'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='AirDrop',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['static\\icon.ico'],
    version=version_info,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='AirDrop',
)
