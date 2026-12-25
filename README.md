<p align="center">
  <img src="static/icon.svg" width="112" height="112" alt="AirDrop for Windows icon, a blue PC and a red phone made of glass" />
</p>

<h1 align="center">AirDrop for Windows and iPhone</h1>

<p align="center">Send photos, files, links and copied text between an iPhone and a Windows PC over your own Wi-Fi.<br />Free and open source. No cable, no cloud, no app on the phone.</p>

<p align="center">
  <a href="https://github.com/vinitgirdhar/Airdrop/releases/latest/download/AirDrop-Setup.exe"><b>Download for Windows</b></a> &nbsp;·&nbsp; <a href="https://airdrop-for-windows.vercel.app">Website</a> &nbsp;·&nbsp; <a href="#set-up-the-ios-shortcut">iOS Shortcut</a> &nbsp;·&nbsp; <a href="#credits">Credits</a>
</p>

<p align="center">
  <a href="https://airdrop-for-windows.vercel.app"><img src="site/demo.webp" width="820" alt="A photo flies from an iPhone to a Windows PC and lands as a notification with a Copy button" /></a>
</p>

An independent project, not made by, connected with or approved by Apple. AirDrop and iPhone are trademarks of Apple Inc.

## One window on the PC

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/window-dark.webp" />
  <img src="docs/window-light.webp" width="820" alt="The AirDrop window on Windows: a PC and an iPhone joined by a line, buttons to choose files or send the clipboard, and a list of recent photos, links and texts" />
</picture>
</p>

Drop files anywhere on the window and they show up on the phone. **Send clipboard** sends whatever you copied last. Every file type goes through byte for byte, with its own name; zip folders first. Close the window and AirDrop keeps receiving in the tray.

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/settings-dark.webp" />
  <img src="docs/settings-light.webp" width="820" alt="The settings: a sun or a moon over a PC and a phone to choose light or dark, the key on eight flaps, the folder for received files, startup options, the port and the iOS Shortcut" />
</picture>
</p>

The PC can be light, dark or follow Windows; choose it in **Settings**. The iPhone page always follows the iPhone.

## One page on the iPhone

Nothing to install. Scan the code in the PC window and Safari opens, already paired. It stays paired. One tap does what you would expect:

- A **link** opens in the browser.
- A **text** is copied. A link inside it gets its own button.
- A **video** or a **song** plays on the page, with a button to save it.
- A **photo** or any other **file** is saved to Files. Tap the small picture to see the photo large, then touch and hold it to add it to Photos.

A saved video moves to Photos from the Files app: open it there, tap Share, then Save Video.

Add the page to the Home Screen and it opens like an app. **Save** then opens a small page of its own that starts the download. Close it to be back in the app.

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/phone-dark.webp" />
  <img src="docs/phone-light.webp" width="300" alt="The AirDrop page on an iPhone with a round button to send photos or files, and a link, a text, a photo and a document from the PC" />
</picture>
</p>

## Notifications you can use

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/card-dark.webp" />
  <img src="docs/card-light.webp" width="404" alt="Three notification cards on Windows: three photos, a link and a text, each with a Copy button" />
</picture>
</p>

A small card shows each arrival at the bottom right of the screen. **Copy** puts a text, a photo or a whole batch of files on the clipboard. A click on the card opens the link in your default browser, opens the file, or copies the text. The card stays away while a film, a game or a presentation fills the screen. With a screen reader on, Windows' own notifications take its place.

## How do I send files from an iPhone to a Windows PC?

1. [Download AirDrop-Setup.exe](https://github.com/vinitgirdhar/Airdrop/releases/latest/download/AirDrop-Setup.exe) and open it. It needs Windows 10 or 11 (64-bit) and no administrator.
2. The file is not signed yet, so Windows may say that it does not know the publisher. Choose **More info**, then **Run anyway**.
3. Start AirDrop. When Windows asks whether it may use the network, choose **Allow**, or the iPhone cannot reach it. If you chose Cancel, AirDrop says that Windows blocks your phone and has a button that lifts the block.
4. Point the iPhone camera at the code in the window and open the link.
5. Pick photos or files on that page. They land in your Downloads folder.

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/connect-dark.webp" />
  <img src="docs/connect-light.webp" width="620" alt="The window with the pairing code: Scan to connect" />
</picture>
</p>

Both devices have to be on the same Wi-Fi, or the PC on the hotspot of the iPhone. If the page does not load, choose "Not loading? Use the IP address". To put the page on the Home Screen, choose Share in Safari, then Add to Home Screen.

AirDrop starts with Windows. To update, run the newest setup file: the key, the device code and the paired phone stay. If AirDrop Plus is on the PC, AirDrop takes over its key, device code, port and folder, so the phone stays connected. Only the public key 123456 is replaced. AirDrop then starts with Windows in its place, and you can uninstall AirDrop Plus. Uninstalling leaves the settings in `%APPDATA%\AirDrop`.

## Set up the iOS Shortcut

Optional. It adds your PC to the share menu of the iPhone and to a double tap on its back. The same guide is in the app, under Settings, with a code that opens a page with your own values ready to copy.

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/shortcut-dark.webp" />
  <img src="docs/shortcut-light.webp" width="820" alt="Five steps on an iPhone: fill in DeviceID, Key and Port, choose AirDrop Plus in the share menu, tap Always Allow, tap Add to Home Screen, tap the back of the phone" />
</picture>
</p>

<img src="docs/shortcut-qr.png" width="150" align="right" alt="QR code of the iOS Shortcut" />

1. **Install it.** In the app, open Settings, then iOS Shortcut, and scan the code there with the iPhone. On the page that opens, tap Get the Shortcut, then Add Shortcut. The code here and this [link](https://www.icloud.com/shortcuts/87c14547b1de4195b903ce1d18495c2f) lead to the same Shortcut, without your values. It is called AirDrop Plus there, the name its author gave it.
2. **Fill in your values.** Back on that page, each button copies a value and opens the Shortcut. Paste it into the list at the top: `DeviceID`, `Key`, and `Port` if it is not 53843. iOS lets no app or page fill in a Shortcut by itself, so this has to be done once by hand.
3. **Share something.** Open a photo, tap Share, scroll down and choose AirDrop Plus. If the iPhone asks for access the first time, tap Always Allow.
4. **Add it to the Home Screen.** Open the Shortcut again, tap the small arrow beside its name, then Add to Home Screen. Tapping it there sends or fetches what was copied.
5. **Double tap.** On iPhone 8 or later: Settings, Accessibility, Touch, Back Tap, Double Tap, then AirDrop Plus.

Text files (`.txt`, `.rtf`, `.htm`, `.html`) sent with the Shortcut go to the PC's clipboard, as this is how it sends text. The web page always saves them as files.

## Questions

**Does Apple's AirDrop work with Windows?** Apple's own AirDrop has no Windows version. This is a separate app with the same idea, for an iPhone on one side and a Windows PC on the other. It does not speak Apple's protocol, so the PC does not show up in the AirDrop list of the share sheet. The optional Shortcut fills that place.

**Does it need the internet?** Only to download. Transfers stay on your Wi-Fi.

**Does it work away from home?** Yes, without any Wi-Fi around. Turn on Personal Hotspot on the iPhone, connect the PC to it and open the page. When the page cannot reach the PC, it says so and connects by itself as soon as both are on the same network. For that the iPhone keeps a copy of the page from the last time it was connected.

**Can it send videos of several gigabytes?** Yes, in both directions. A file from the iPhone travels in pieces. If the phone locks or the Wi-Fi drops, sending goes on where it stopped as soon as the page is open again.

**Do videos keep their full quality?** AirDrop never changes a file. iOS does, though: it may convert a video that you pick from Photos on any web page. To send the original, share the video to Files first (Share, then Save to Files) and pick it there.

**Is it private?** Nothing passes through a server on the internet. The connection itself is not encrypted, so use it on networks you trust. More under [Security](#security).

**When does something else fit better?** [LocalSend](https://localsend.org) covers more systems and encrypts transfers, with an app on every device. [PairDrop](https://pairdrop.net) needs no installation at all, with its page open on both sides. AirDrop is for one iPhone and one PC that should simply stay connected, with a PC that receives in the background and puts text straight on the clipboard.

## Security

- The key travels over plain HTTP. Use networks you trust, as anyone able to watch the traffic can read it.
- The pairing code contains the key. Create a new key in Settings if someone else has scanned it. Phones then have to pair again.
- "Allow phones through Windows Firewall" turns the rules that block AirDrop into ones that let phones in, or adds one, on every network. Windows asks you first, and only its own `netsh` gets administrator rights, never AirDrop. The rule belongs to the program that runs the app. From source that program is `python.exe` itself, so use the packaged app on public Wi-Fi.
- The phone can only download what the PC offered: files you added in the window or copied to the clipboard.

## Configuration

The folder, theme, startup options, key and port are in Settings; the rest is only in the file. The file is `%APPDATA%\AirDrop\config.ini`, so updates keep it, or `config/config.local.ini` when run from source (ignored by git). Both are created on first start. Restart after editing it by hand.

| Name | Meaning |
| --- | --- |
| `key` | Shared secret. A random one is created on first start. |
| `port` | Port of the local server. |
| `save_path` | Folder for received files. Empty means `%USERPROFILE%\Downloads`. |
| `device_id` | Six-character device code, created on first start. |
| `theme` | Look of the PC window and its notifications: `system`, `light` or `dark`. |
| `auto_start` | Launch when Windows starts (`1` or `0`). |
| `startup_notify` | Show a notification when the app starts (`1` or `0`). |
| `show_icon` | Set to `0` to run without a tray icon and without a window. |
| `basic_notifier` | Set to `1` for Windows' plain notifications instead of the card. |

`airdrop.log` in the same folder notes when the app started, closed or failed. It never contains the key or anything you sent.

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

<details>
<summary><b>API</b>, for your own Shortcuts and scripts</summary>

Send the key in the `Authorization` header. The Shortcut routes also need `ShortcutVersion`, the lowest app version the Shortcut works with. App 2.9 accepts every version up to 2.9.

**Shortcut routes**

| Method and path | Fields | Result |
| --- | --- | --- |
| `POST /file/send` | `file`, `filename`, `notify_content` (file names, one per line, on the last request) | JSON |
| `POST /file/send/list` | `file_list` (names, one per line), sent before the files | JSON |
| `POST /file/receive` | `path`, as returned by `/clipboard/receive` | The file, or 403 if the PC did not offer it |
| `POST /clipboard/send` | `clipboard`, as a form field, JSON or raw text | JSON |
| `GET /clipboard/receive` | | JSON, see below |

`/clipboard/receive` answers with `{"success": true, "msg": "", "data": {"type": …, "data": …}}`. The type is `text` (a string), `file` (a list of paths) or `img` (a Base64 image).

**Phone web app routes**

| Method and path | Purpose |
| --- | --- |
| `GET /app` | The web app. No key needed, it holds no data. |
| `GET /api/state` | PC name and the items waiting for the phone |
| `POST /api/clipboard` | Add the PC clipboard to those items |
| `POST /api/items/<id>/saved` | Mark an item as saved |
| `GET /api/upload` | How many bytes of a file are on the PC. `name`, `size` and `modified` in the address tell which file. |
| `PUT /api/upload` | The next piece of that file as the body, with its `offset`. 409 if another piece is next. |
| `DELETE /api/upload` | Throw away what has arrived of it |
| `POST /api/upload/stopped` | Tell the PC that an upload was cancelled |
| `GET /dl/<id>`, `GET /dl/<id>/thumb` | Download or preview an item. The long random id is the permission. |
| `GET /get/<id>` | A page that starts the download |

</details>

## Credits

This app exists because two people shared their work first.

- **[Airdrop-Plus](https://github.com/Ilikectrlmusic/Airdrop-Plus)** by [Ilikectrlmusic](https://github.com/Ilikectrlmusic) is the project this one was forked from. The Windows tray app, the way the PC and the iPhone talk to each other and the iOS Shortcut come from there. The Shortcut is still the author's own.
- **[air-drop-plus](https://gitee.com/yeytytytytyytyt/air-drop-plus)** by yeytytytytyytyt is the original that Airdrop-Plus was built on.

New in this version are the page for the iPhone, the window and the notification card, the icon, and a setup file that needs no administrator. If AirDrop is useful to you, give their projects a star as well.

The [Red Hat fonts](https://github.com/RedHatOfficial/RedHatFont) are under the SIL Open Font License.

## License

[MIT](LICENSE), like the projects it is based on.
