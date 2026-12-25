import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import firewall

APP = r'C:\Programs\AirDrop\AirDrop.exe'


def rule(program: str | None, action: int = firewall.BLOCK, direction: int = firewall.INBOUND) -> SimpleNamespace:
    return SimpleNamespace(ApplicationName=program, Action=action, Direction=direction, Enabled=True)


class FirewallTest(unittest.TestCase):
    def setUp(self):
        firewall._ask_windows.cache_clear()
        self.addCleanup(firewall._ask_windows.cache_clear)

    def test_only_the_blocks_of_this_program_are_lifted(self):
        # Windows writes the path of its own rules in lower case.
        own_block = rule(APP.lower())
        others = [rule(r'c:\other\airdrop.exe'), rule(None), rule(APP, action=1), rule(APP, direction=2)]
        with patch('firewall.win32com.client.Dispatch', return_value=Mock(Rules=[own_block, *others])), \
                patch('firewall.os.path.exists', return_value=True), patch('firewall._run_netsh') as netsh:
            firewall.configure_network_permission(APP)
        self.assertFalse(own_block.Enabled)
        self.assertTrue(all(other.Enabled for other in others))
        added = [call.args[0] for call in netsh.call_args_list if 'add' in call.args[0]]
        self.assertTrue(any('dir=in' in rule and f'program={APP}' in rule for rule in added))

    def test_windows_is_not_asked_all_the_time(self):
        manager = Mock()
        manager.IsPortAllowed.return_value = (False, False)
        with patch('firewall.win32com.client.Dispatch', return_value=manager), \
                patch('firewall.time.monotonic', side_effect=[100, 101, 106]):
            self.assertEqual([firewall.is_blocked(80) for _ in range(3)], [True] * 3)
        self.assertEqual(manager.IsPortAllowed.call_count, 2)

    def test_permission_counts_only_when_windows_lets_phones_in(self):
        manager = Mock()
        manager.IsPortAllowed.side_effect = [(False, False), (False, False), (True, False)]
        with patch('firewall.win32com.client.Dispatch', return_value=manager), \
                patch('firewall.run_elevated_task', return_value=0):
            self.assertTrue(firewall.is_blocked(80))
            with self.assertRaises(PermissionError):
                firewall.ensure_network_permission(80)
            firewall.ensure_network_permission(80)
            self.assertFalse(firewall.is_blocked(80))


if __name__ == '__main__':
    unittest.main()
