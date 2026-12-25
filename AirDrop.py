import logging
import os
import sys
import threading
import time
import urllib.request

from config import Config, own_copy
from desktop_ui import Api, DesktopWindow, bring_to_front, running_window, tray_icon
from firewall import configure_network_permission, is_blocked
from hub import Hub, clear_clipboard_images
import utils
from mdns import MdnsAdvertiser
from notifier import INotifier, create_notifier
from popup import Popup
from server import Server
from startup import BACKGROUND_FLAG, repair_startup
from win_elevate import ELEVATED_TASK_FLAG, TASK_CONFIGURE_FIREWALL


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def _handle_elevated_task_mode():
    if len(sys.argv) < 3 or sys.argv[1] != ELEVATED_TASK_FLAG:
        return

    task_name = sys.argv[2]
    try:
        if task_name == TASK_CONFIGURE_FIREWALL:
            if len(sys.argv) != 4:
                raise ValueError("Invalid arguments for elevated firewall setup.")
            configure_network_permission(sys.argv[3])
            sys.exit(0)

        raise ValueError(f"Unknown elevated task: {task_name}")
    except Exception:
        sys.exit(1)


_handle_elevated_task_mode()


def _choose_notifier() -> INotifier:
    """The animated card, except where only Windows' own notifications work: without a window, or read aloud."""
    if not config.show_icon or config.basic_notifier or utils.is_screen_reader_on():
        return create_notifier(config.basic_notifier)
    return Popup(hub)


SHIPPED_CONFIG = os.path.join(SCRIPT_DIR, 'config', 'config.ini')
config = Config(own_copy(SHIPPED_CONFIG), SHIPPED_CONFIG)
hub = Hub()
notifier = _choose_notifier()
mdns_advertiser: MdnsAdvertiser | None = None
# Settings can change config.port, but the server keeps this one until the app restarts.
LISTEN_PORT = config.port
network = {'ip': '127.0.0.1', 'port': LISTEN_PORT, 'mdns': False, 'server_error': None}
http_server = Server(config, notifier, hub)
mdns_lock = threading.Lock()
stop_event = threading.Event()
server_thread: threading.Thread | None = None
recovery_thread: threading.Thread | None = None


def _refresh_mdns(local_ip: str | None = None) -> tuple[str, str | None]:
    global mdns_advertiser, network

    if local_ip is None:
        local_ip = utils.get_local_ipv4()

    with mdns_lock:
        old_advertiser = mdns_advertiser
        mdns_advertiser = None
        if old_advertiser is not None:
            try:
                old_advertiser.stop()
            except Exception:
                pass

        try:
            advertiser = MdnsAdvertiser(config.device_id, LISTEN_PORT, local_ip)
            advertiser.start()
            mdns_advertiser = advertiser
            network = {**network, 'ip': local_ip, 'mdns': True}
            return local_ip, None
        except Exception as e:
            mdns_advertiser = None
            network = {**network, 'ip': local_ip, 'mdns': False}
            return local_ip, str(e)


def _run_http_server():
    global network
    try:
        listener = http_server.listen(host='0.0.0.0', port=LISTEN_PORT)
        network = {**network, 'server_error': None}
        listener.run()
    except Exception as e:
        # The recovery monitor keeps retrying. Only the first failure is news.
        is_news = network['server_error'] != str(e)
        network = {**network, 'server_error': str(e)}
        if is_news:
            logging.error('Port %s did not open: %s', LISTEN_PORT, e)
            notifier.notify('Phones cannot connect', f'Port {LISTEN_PORT} did not open. You can change it in Settings.')


def _start_http_server_thread():
    global server_thread
    if server_thread is not None and server_thread.is_alive():
        return
    server_thread = threading.Thread(
        target=_run_http_server,
        name='AirDrop-HTTPServer',
        daemon=True,
    )
    server_thread.start()


def _is_http_server_healthy(timeout_seconds: float = 2.0) -> bool:
    try:
        url = f'http://127.0.0.1:{LISTEN_PORT}/device/info'
        req = urllib.request.Request(url, headers={'Connection': 'close'})
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            status = getattr(resp, 'status', 200)
            return int(status) == 200
    except Exception:
        return False


def _warn_if_blocked(known: bool = False) -> bool:
    """Neither the phone nor Windows says why nothing arrives, so AirDrop has to."""
    blocked = is_blocked(LISTEN_PORT)
    # On the first start the setup asks for permission anyway.
    if blocked and not known and not config.is_first_run:
        notifier.notify('Windows blocks your phone', 'Open AirDrop and click Allow.')
    return blocked


def _recovery_monitor(initial_signature: tuple[str, ...], blocked: bool):
    check_interval = 8.0
    force_refresh_seconds = 60.0
    last_tick = time.monotonic()
    last_mdns_refresh = last_tick
    last_signature = initial_signature if initial_signature else utils.get_network_signature()
    failed_health_checks = 0

    while not stop_event.wait(check_interval):
        now = time.monotonic()
        woke_from_sleep = (now - last_tick) > (check_interval * 3)
        last_tick = now
        blocked = _warn_if_blocked(blocked)

        current_signature = utils.get_network_signature()
        if not current_signature:
            current_signature = (utils.get_local_ipv4(),)
        current_ip = current_signature[0]

        network_changed = current_signature != last_signature
        periodic_refresh_due = (now - last_mdns_refresh) >= force_refresh_seconds
        if woke_from_sleep or network_changed or periodic_refresh_due:
            worked_before = network['mdns']
            _, mdns_error = _refresh_mdns(current_ip)
            if mdns_error is not None and worked_before:
                logging.error('mDNS did not start again: %s', mdns_error)
                notifier.notify(
                    'Phones may not find this PC',
                    'Its name does not work on this network. Open Connect phone and use the IP address.',
                )
            last_signature = current_signature
            last_mdns_refresh = now

        if _is_http_server_healthy():
            failed_health_checks = 0
            continue

        failed_health_checks += 1
        if failed_health_checks >= 3:
            if server_thread is None or not server_thread.is_alive():
                _start_http_server_thread()
            failed_health_checks = 0


def _start_recovery_monitor(initial_signature: tuple[str, ...], blocked: bool):
    global recovery_thread
    if recovery_thread is not None and recovery_thread.is_alive():
        return

    recovery_thread = threading.Thread(
        target=lambda: _recovery_monitor(initial_signature, blocked),
        name='AirDrop-RecoveryMonitor',
        daemon=True,
    )
    recovery_thread.start()


def run_ui():
    """Tray icon plus window. Blocks until the user exits from the tray."""
    api = Api(
        config, hub, os.path.abspath(__file__), lambda: {**network, 'blocked': is_blocked(LISTEN_PORT)})
    window = DesktopWindow(api, hidden=BACKGROUND_FLAG in sys.argv)
    if isinstance(notifier, Popup):
        notifier.open(api, window)

    icon = tray_icon(window)
    icon.run_detached()

    window.run()

    stop_event.set()
    icon.stop()
    with mdns_lock:
        if mdns_advertiser is not None:
            mdns_advertiser.stop()


def _show_running_copy():
    """Bring up the window of the copy that is already running, which may itself still be starting."""
    deadline = time.monotonic() + 10
    while config.show_icon and time.monotonic() < deadline:
        handle = running_window()
        if handle:
            bring_to_front(handle)
            return
        time.sleep(0.2)
    create_notifier(config.basic_notifier).notify(
        'AirDrop is already running', 'It works in the background, without a window.')


def start_server():
    if not utils.is_first_copy():
        if BACKGROUND_FLAG not in sys.argv:
            _show_running_copy()
        sys.exit()

    if not config.is_first_run:
        repair_startup(config.auto_start)

    folder_found = os.path.exists(config.save_path)
    if not folder_found:
        # An unplugged drive must not lock the user out of the window where they can pick another folder.
        missing, config.save_path = config.save_path, os.path.join(os.path.expanduser('~'), 'Downloads')
        notifier.notify('Folder not found', f'{missing} is not available. Files go to Downloads for now.')

    clear_clipboard_images()
    try:
        stop_event.clear()
        _start_http_server_thread()
        network_signature = utils.get_network_signature()
        preferred_ip = network_signature[0] if len(network_signature) > 0 else None
        local_ip, mdns_error = _refresh_mdns(preferred_ip)
        if not network_signature:
            network_signature = (local_ip,)
        blocked = _warn_if_blocked()
        _start_recovery_monitor(network_signature, blocked)

        # Bad news came with a notification of its own, which this one must not cover.
        if config.startup_notify and folder_found and not blocked and network['server_error'] is None:
            host = local_ip if mdns_error else f'{config.device_id}.local'
            notifier.notify(
                'AirDrop is ready', f'Phones reach it at http://{host}:{LISTEN_PORT}. Files go to {config.save_path}.')
    except Exception as e:
        logging.exception('Startup failed')
        notifier.notify('Something went wrong', str(e))


def run_main_loop():
    if config.show_icon:
        run_ui()
    else:
        # Keep daemon HTTP/mDNS workers alive without a tray icon or window.
        while not stop_event.wait(1.0):
            pass


if __name__ == '__main__':
    utils.wait_for_parent_restart_exit()
    start_server()
    run_main_loop()
