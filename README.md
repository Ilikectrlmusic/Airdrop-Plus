<p align="center">
  <img src="static/icon.svg" width="128" height="128" alt="AirDrop icon" />
</p>

<h1 align="center">AirDrop</h1>

<p align="center">Send photos, files and copied text between an iPhone and a Windows PC over your own Wi-Fi.</p>

## Features

- **Nothing to install on the phone.** Scan the code in the PC window and the phone web app opens in Safari, already paired.
- **Any file type, both ways.** Files arrive byte for byte with their original name. Folders have to be zipped first.
- **Drag files onto the PC window** and they show up on the phone. The clipboard goes over with one button.
- **Notifications you can use.** A small card shows what arrived. One click copies it, ready to paste, another opens it.
- **Optional iOS Shortcut** for sending from the share sheet or with a double back tap.
- **Stays local.** The two devices talk to each other directly, and every request needs your key.
- Light and dark themes. Motion is reduced when the system asks for it.

## Requirements

- Windows 10 or 11
- [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) (already part of Windows 11)
- Both devices on the same Wi-Fi, or the PC connected to the iPhone hotspot
- Bonjour Print Services for Windows, so the phone can find `<device_id>.local`. Without it, choose "Not loading? Use the IP address" under the code.
- Python 3.10 or newer, only to run from source

## Install

There is no download yet, so build the app once and install it. This needs Python and no administrator:

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File .\scripts\build_exe.ps1 -CleanOutput
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
```

AirDrop is then on the desktop, in the Start menu and under Settings > Apps > Installed apps, and it starts with Windows. When Windows asks whether AirDrop may use the network, choose Allow, or the iPhone cannot reach it. If you chose Cancel, AirDrop says that Windows blocks your phone and has a button that lifts the block.

To update, run the last two lines again. The key, the device code and the paired phone stay. An icon on the Home Screen keeps its old picture and name until you remove it and add it again. Uninstalling from Installed apps leaves the settings in `%APPDATA%\AirDrop`.

## Run from source

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python AirDrop.py
```

Closing the window keeps the app receiving in the tray. Start it again, or click the tray icon, to bring the window back. `--background` starts it in the tray.

Run the tests with:

```powershell
.venv\Scripts\python -m unittest discover -s tests
```

## Connect the iPhone

1. Open AirDrop on the PC and follow the short setup.
2. Point the iPhone camera at the code and open the link.
3. Optional: in Safari, choose Share, then Add to Home Screen.

### What happens to what you send

| From the phone | On the PC |
| --- | --- |
| Photos, videos, documents and any other file | Saved to your save folder |
| Text you type or paste into Send text | Copied to the clipboard |
| Text or a link shared from the iOS Shortcut | Copied to the clipboard |

A card at the bottom right shows each arrival. **Copy** puts a text, a photo or a whole batch of files on the clipboard. The button next to it opens the link or the file, or shows the files in their folder. The card stays away while a film, a game or a presentation fills the screen. With a screen reader on, Windows' own notifications take its place.

The Shortcut sends shared text as a small text file, so on that route `.txt`, `.rtf`, `.htm` and `.html` files that contain text also go to the clipboard. The web app always saves them as files.

### Set up the iOS Shortcut

The window has a guide under Settings, "iOS Shortcut for the share sheet". You can also use the [Shortcut link](https://www.icloud.com/shortcuts/87c14547b1de4195b903ce1d18495c2f) or this code:

![Shortcut QR code](static/QR_code.PNG)

The Shortcut asks for the device code, port and key. All three are shown in the guide and in Settings.

![Entering the device code](static/DeviceID.GIF)

| Add to Home Screen | Double back tap (iPhone 8 or newer) |
| --- | --- |
| ![Add to Home Screen](static/Home_screen.GIF) | ![Set up double back tap](static/Double_tap.GIF) |

## Configuration

The folder, startup options, key and port are in Settings; the rest is only in the file. The file is `%APPDATA%\AirDrop\config.ini`, so updates keep it, or `config/config.local.ini` when run from source (ignored by git). Both are created on first start. Restart after editing it by hand.

| Name | Meaning |
| --- | --- |
| `key` | Shared secret. A random one is created on first start. |
| `port` | Port of the local server. |
| `save_path` | Folder for received files. Empty means `%USERPROFILE%\Downloads`. |
| `device_id` | Six-character device code, created on first start. |
| `auto_start` | Launch when Windows starts (`1` or `0`). |
| `startup_notify` | Show a notification when the app starts (`1` or `0`). |
| `show_icon` | Set to `0` to run without a tray icon and without a window. |
| `basic_notifier` | Set to `1` for Windows' plain notifications instead of the card. |

## Security

- The key travels over plain HTTP. Use networks you trust, as anyone able to watch the traffic can read it.
- The pairing code contains the key. Create a new key in Settings if someone else has scanned it. Phones then have to pair again.
- "Allow phones through Windows Firewall" turns the rules that block AirDrop into ones that let phones in, or adds one, on every network. Windows asks you first, and only its own `netsh` gets administrator rights, never AirDrop. The rule belongs to the program that runs the app. From source that program is `python.exe` itself, so use the packaged app on public Wi-Fi.
- The phone can only download what the PC offered: files you added in the window or copied to the clipboard.

## API

Send the key in the `Authorization` header. The Shortcut routes also need `ShortcutVersion`, the lowest app version the Shortcut works with. App 1.7 accepts 1.5, 1.6 and 1.7.

### Shortcut routes

| Method and path | Fields | Result |
| --- | --- | --- |
| `POST /file/send` | `file`, `filename`, `notify_content` (file names, one per line, on the last request) | JSON |
| `POST /file/send/list` | `file_list` (names, one per line), sent before the files | JSON |
| `POST /file/receive` | `path`, as returned by `/clipboard/receive` | The file, or 403 if the PC did not offer it |
| `POST /clipboard/send` | `clipboard`, as a form field, JSON or raw text | JSON |
| `GET /clipboard/receive` | | JSON, see below |

`/clipboard/receive` answers with `{"success": true, "msg": "", "data": {"type": …, "data": …}}`. The type is `text` (a string), `file` (a list of paths) or `img` (a Base64 image).

### Phone web app routes

| Method and path | Purpose |
| --- | --- |
| `GET /app` | The web app. No key needed, it holds no data. |
| `GET /api/state` | PC name and the items waiting for the phone |
| `POST /api/clipboard` | Add the PC clipboard to those items |
| `POST /api/items/<id>/saved` | Mark an item as saved |
| `POST /api/upload/stopped` | Tell the PC that an upload was cancelled |
| `GET /dl/<id>`, `GET /dl/<id>/thumb` | Download or preview an item. The long random id is the permission. |

## Setup file for other PCs

`install.ps1` covers the PC you build on. For a single setup file with Bonjour included, build the app, install Inno Setup into `installer\InnoSetup`, put `Bonjour64.msi` into `installer\`, then run:

```powershell
.\installer\InnoSetup\ISCC.exe .\installer\AirDropInstaller.iss
```

## License

MIT, see `LICENSE`. Based on [Airdrop-Plus](https://github.com/Ilikectrlmusic/Airdrop-Plus) by Ilikectrlmusic, itself built on [air-drop-plus](https://gitee.com/yeytytytytyytyt/air-drop-plus) by yeytytytytyytyt. The Red Hat fonts in `web/fonts` use the SIL Open Font License.
