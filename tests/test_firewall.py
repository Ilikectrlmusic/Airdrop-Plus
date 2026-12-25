import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pywintypes

import firewall

APP = r'C:\Programs\AirDrop\AirDrop.exe'
ALLOW, OUTBOUND = 1, 2


def rule(name='airdrop.exe', program: str | None = APP.lower(), action=firewall.BLOCK, direction=firewall.INBOUND,
         enabled=True) -> SimpleNamespace:
    # Windows writes the path of its own rules in lower case.
    return SimpleNamespace(Name=name, ApplicationName=program, Action=action, Direction=direction, Enabled=enabled)


class FirewallTest(unittest.TestCase):
    def setUp(self):
        firewall._ask_windows.cache_clear()
        self.addCleanup(firewall._ask_windows.cache_clear)

    def change(self, *rules) -> str:
        with patch('firewall.win32com.client.Dispatch', return_value=Mock(Rules=rules)), patch('firewall.PROGRAM', APP):
            return ' '.join(firewall._missing_change(firewall._own_rules()))

    def test_only_what_is_missing_is_changed(self):
        lift = f'set rule name=airdrop.exe dir=in program={APP.lower()} new action=allow profile=any'
        allow = f'add rule name=AirDrop for phones dir=in action=allow program={APP} profile=any'
        allowed = rule('AirDrop for phones', action=ALLOW)
        self.assertEqual(self.change(rule(), rule(), allowed), lift)
        self.assertEqual(self.change(), allow)
        self.assertEqual(self.change(allowed), '')
        # Somebody's own rule may be for one port or one network only.
        self.assertEqual(self.change(rule(action=ALLOW)), allow)

        others = [rule(program=r'c:\other\airdrop.exe'), rule(program=None), rule(direction=OUTBOUND), rule(enabled=False)]
        self.assertEqual(self.change(*others), allow)

    def test_windows_is_not_asked_all_the_time(self):
        manager = Mock()
        manager.IsPortAllowed.return_value = (False, False)
        with patch('firewall.win32com.client.Dispatch', return_value=manager), \
                patch('firewall.time.monotonic', side_effect=[100, 101, 106]):
            self.assertEqual([firewall.is_blocked(80) for _ in range(3)], [True] * 3)
        self.assertEqual(manager.IsPortAllowed.call_count, 2)

    def test_permission_counts_only_when_windows_lets_phones_in(self):
        manager = Mock(Rules=[rule(program=firewall.PROGRAM)])
        manager.IsPortAllowed.side_effect = [(False, False), (False, False), (True, False), (True, False)]
        with patch('firewall.win32com.client.Dispatch', return_value=manager), \
                patch('firewall._run_as_administrator', return_value=0) as run:
            self.assertTrue(firewall.is_blocked(80))
            with self.assertRaises(PermissionError):
                firewall.ensure_network_permission(80)
            firewall.ensure_network_permission(80)
            self.assertFalse(firewall.is_blocked(80))
            self.assertEqual(run.call_args.args[:3], (firewall.NETSH, 'advfirewall', 'firewall'))
            run.return_value = 1
            with self.assertRaises(PermissionError):
                firewall.ensure_network_permission(80)

    def test_running_as_administrator(self):
        start = firewall.shell.ShellExecuteEx
        without_question = lambda **call: start(**{**call, 'lpVerb': 'open'})
        with patch('firewall.shell.ShellExecuteEx', side_effect=without_question) as execute:
            self.assertEqual(firewall._run_as_administrator(os.environ['COMSPEC'], '/c', 'exit 7'), 7)
        self.assertEqual(execute.call_args.kwargs['lpVerb'], 'runas')
        with patch('firewall.shell.ShellExecuteEx', side_effect=pywintypes.error(1223, 'ShellExecuteEx', 'cancelled')), \
                self.assertRaisesRegex(PermissionError, 'needs your permission'):
            firewall._run_as_administrator(firewall.NETSH)


if __name__ == '__main__':
    unittest.main()
