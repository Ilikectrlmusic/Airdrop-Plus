"""Remembers when the app started, closed or failed. Never what was sent, and never the key."""
import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler

MAX_BYTES = 200_000

log = logging.getLogger('airdrop')


def start_log(folder: str) -> None:
    """Write to airdrop.log in this folder. The app has no console, so an error would leave no trace otherwise."""
    try:
        handler = RotatingFileHandler(
            os.path.join(folder, 'airdrop.log'), maxBytes=MAX_BYTES, backupCount=1, encoding='utf-8')
    except OSError:
        return  # a folder that cannot be written to must not keep the app from starting
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
    logging.getLogger().addHandler(handler)
    log.setLevel(logging.INFO)

    show = sys.excepthook

    def remember(kind, error, trace):
        log.critical('Stopped by an error', exc_info=(kind, error, trace))
        show(kind, error, trace)

    sys.excepthook = remember
    threading.excepthook = lambda failed: log.error(
        'Error in %s', failed.thread and failed.thread.name, exc_info=(failed.exc_type, failed.exc_value, failed.exc_traceback))
