<p align="center">
  <img src="static/icon.svg" width="112" height="112" alt="AirDrop for Windows icon, a blue PC and a red phone made of glass" />
</p>

<h1 align="center">AirDrop for Windows and iPhone</h1>

<p align="center">Send photos, files and copied text between an iPhone and a Windows PC over your own Wi-Fi.<br />Free and open source. No cable, no cloud, no app on the phone.</p>

<p align="center">
  <a href="https://github.com/vinitgirdhar/Airdrop/releases/latest/download/AirDrop-Setup.exe"><b>Download for Windows</b></a> &nbsp;·&nbsp; <a href="https://airdrop-for-windows.vercel.app">See it in motion</a>
</p>

<p align="center">
  <a href="https://airdrop-for-windows.vercel.app"><img src="site/demo.webp" width="820" alt="A photo flies from an iPhone to a Windows PC and lands as a notification with a Copy button" /></a>
</p>

An independent project, not made by, connected with or approved by Apple. AirDrop and iPhone are trademarks of Apple Inc.

## What it does

- **iPhone to PC and back.** Photos, videos, documents, zips: any file type, byte for byte, with its own name. Zip folders first.
- **Copy on the iPhone, paste on Windows.** Text you send lands on the clipboard. One button sends the PC's clipboard to the phone.
- **Notifications you can use.** A small card shows what arrived. One click copies it, another opens it.
- **Nothing to install on the phone.** Scan the code in the PC window and Safari opens, already paired. It stays paired.
- **Drag files onto the PC window** and they show up on the phone.
- **Optional iOS Shortcut** for the share sheet or a double back tap.
- **Stays local.** The two devices talk to each other directly, and a key guards your files and clipboard.
- Light and dark. Motion is reduced when the system asks for it.

## How do I send files from an iPhone to a Windows PC?

1. [Download AirDrop-Setup.exe](https://github.com/vinitgirdhar/Airdrop/releases/latest/download/AirDrop-Setup.exe) and open it. It needs Windows 10 or 11 (64-bit) and no administrator.
2. The file is not signed yet, so Windows may say that it does not know the publisher. Choose **More info**, then **Run anyway**.
3. Start AirDrop. When Windows asks whether it may use the network, choose **Allow**, or the iPhone cannot reach it. If you chose Cancel, AirDrop says that Windows blocks your phone and has a button that lifts the block.
4. Point the iPhone camera at the code in the window and open the link.
5. Pick photos or files on that page. They land in your Downloads folder.

In Safari, choose Share, then Add to Home Screen, and it opens like an app. Both devices have to be on the same Wi-Fi, or the PC on the hotspot of the iPhone. If the page does not load, choose "Not loading? Use the IP address" under the code.

AirDrop starts with Windows and waits in the tray. To update, run the newest setup file. The key, the device code and the paired phone stay. Uninstalling leaves the settings in `%APPDATA%\AirDrop`.

## Questions

**Does Apple's AirDrop work with Windows?** Apple's own AirDrop has no Windows version. This is a separate app with the same idea, for an iPhone on one side and a Windows PC on the other. It does not speak Apple's protocol, so the PC does not show up in the AirDrop list of the share sheet. The optional Shortcut fills that place.

**Does it need the internet?** Only to download. Transfers stay on your Wi-Fi.

**Is it private?** Nothing passes through a server on the internet. The connection itself is not encrypted, so use it on networks you trust. More under [Security](#security).

**When does something else fit better?** [LocalSend](https://localsend.org) covers more systems and encrypts transfers, with an app on every device. [PairDrop](https://pairdrop.net) needs no installation at all, with its page open on both sides. AirDrop is for one iPhone and one PC that should simply stay connected, with a PC that receives in the background and puts text straight on the clipboard.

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

## Build it yourself

This needs Python 3.10 or newer and no administrator:

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

Run it from source, or build and install it for your account:

```powershell
.venv\Scripts\python AirDrop.py
```

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_exe.ps1 -CleanOutput
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
```

Closing the window keeps the app receiving in the tray. Start it again, or click the tray icon, to bring the window back. `--background` starts it in the tray.

Run the tests with:

```powershell
.venv\Scripts\python -m unittest discover -s tests
```

GitHub builds the setup file with [Inno Setup](https://jrsoftware.org/isinfo.php) and tries it on a clean Windows with every push. Pushing a tag named after the version in `config/config.ini` publishes it as a release. The website is the folder `site`, plain HTML without a build.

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

Send the key in the `Authorization` header. The Shortcut routes also need `ShortcutVersion`, the lowest app version the Shortcut works with. App 2.0 accepts every version up to 2.0.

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

## License

MIT, see `LICENSE`. Based on [Airdrop-Plus](https://github.com/Ilikectrlmusic/Airdrop-Plus) by Ilikectrlmusic, itself built on [air-drop-plus](https://gitee.com/yeytytytytyytyt/air-drop-plus) by yeytytytytyytyt. The Red Hat fonts in `web/fonts` use the SIL Open Font License.
