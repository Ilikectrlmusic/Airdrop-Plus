import unittest

from zeroconf import DNSIncoming, DNSOutgoing, DNSQuestion
from zeroconf.const import _FLAGS_QR_QUERY, _FLAGS_QR_RESPONSE

from mdns import answer_for

HOST, IP = 'k3x9ab.local', '192.168.0.9'
A, AAAA, HTTPS, NSEC = 1, 28, 65, 47


def packet(*kinds, name='k3x9ab.local.', unicast=False, flags=_FLAGS_QR_QUERY):
    out = DNSOutgoing(flags)
    for kind in kinds:
        out.add_question(DNSQuestion(name, kind, 0x8001 if unicast else 1))
    return out.packets()[0]


class NameOnTheNetworkTests(unittest.TestCase):
    def test_phone_learns_at_once_that_the_name_has_only_an_ipv4_address(self):
        # Without this an iPhone waits seconds for an IPv6 address before it opens the page.
        for kinds in ((AAAA,), (HTTPS,), (A, AAAA, HTTPS)):
            records = {r.type: r for r in DNSIncoming(answer_for(packet(*kinds), HOST, IP)).answers()}
            self.assertEqual(set(records), {A, NSEC})
            self.assertEqual({r.name for r in records.values()}, {'k3x9ab.local.'})
            self.assertEqual(records[A].address, bytes([192, 168, 0, 9]))
            self.assertEqual(records[NSEC].rdtypes, [A])  # the types there are, not the missing ones

    def test_a_name_counts_in_any_case(self):
        self.assertIsNotNone(answer_for(packet(AAAA, name='K3X9AB.local.'), HOST, IP))

    def test_nothing_else_gets_an_answer(self):
        for data in (packet(AAAA, name='other.local.'), packet(AAAA, flags=_FLAGS_QR_RESPONSE), packet(12), b'', b'\x00' * 11, b'\xff' * 40):
            self.assertIsNone(answer_for(data, HOST, IP))


if __name__ == '__main__':
    unittest.main()
