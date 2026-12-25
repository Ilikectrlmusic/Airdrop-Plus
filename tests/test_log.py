import logging
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from log import log, start_log


class LogTests(unittest.TestCase):
    def test_errors_in_the_background_leave_a_trace(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(sys, 'excepthook'), \
                patch.object(threading, 'excepthook'), patch.object(logging.getLogger(), 'handlers', []):
            start_log(folder)
            log.info('Started')
            thread = threading.Thread(target=lambda: 1 / 0, name='Worker')
            thread.start()
            thread.join()
            logging.getLogger().handlers[0].close()
            text = (Path(folder) / 'airdrop.log').read_text(encoding='utf-8')
        self.assertIn('INFO Started', text)
        self.assertIn('Error in Worker', text)
        self.assertIn('ZeroDivisionError', text)

    def test_a_missing_folder_does_not_stop_the_app(self):
        with patch.object(logging.getLogger(), 'handlers', []):
            start_log(str(Path(tempfile.gettempdir()) / 'no such folder' / 'here'))


if __name__ == '__main__':
    unittest.main()
