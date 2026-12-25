import logging
import socket
import threading
import time
from typing import Optional

from zeroconf import DNSAddress, DNSIncoming, DNSNsec, DNSOutgoing, IPVersion, ServiceInfo, Zeroconf
from zeroconf.const import (
    _CLASS_IN, _CLASS_UNIQUE, _FLAGS_AA, _FLAGS_QR_RESPONSE, _TYPE_A, _TYPE_AAAA, _TYPE_ANY, _TYPE_NSEC)

GROUP, PORT = '224.0.0.251', 5353
TYPE_HTTPS = 65
TTL = 120


def answer_for(packet: bytes, host: str, ip: str) -> bytes | None:
    """What to say to a question about this PC: its IPv4 address, and that there is nothing else.

    An iPhone asks for an IPv6 address as well, and waits seconds for one until it hears that there is none.
    """
    question = DNSIncoming(packet)
    asked = {(q.name.lower().rstrip('.'), q.type) for q in question.questions}
    if not question.valid or not question.is_query() or not asked & {
            (host, kind) for kind in (_TYPE_A, _TYPE_AAAA, TYPE_HTTPS, _TYPE_ANY)}:
        return None
    name, unique = f'{host}.', _CLASS_IN | _CLASS_UNIQUE
    out = DNSOutgoing(_FLAGS_QR_RESPONSE | _FLAGS_AA)
    out.add_answer_at_time(DNSAddress(name, _TYPE_A, unique, TTL, socket.inet_aton(ip)), 0)
    out.add_answer_at_time(DNSNsec(name, _TYPE_NSEC, unique, TTL, name, [_TYPE_A]), 0)
    return out.packets()[0]


class NameAnswers:
    """Sends answer_for() beside zeroconf, which says it for the wrong name and lists the wrong types (0.148)."""

    def __init__(self, host: str, ip: str):
        self._host, self._ip = host, ip
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._socket.bind(('', PORT))
            here = socket.inet_aton(ip)
            self._socket.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(GROUP) + here)
            self._socket.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, here)
            self._socket.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
        except OSError:
            self._socket.close()
            raise
        threading.Thread(target=self._run, name='AirDrop-NameAnswers', daemon=True).start()

    def _run(self):
        while self._socket.fileno() != -1:
            try:
                packet, _ = self._socket.recvfrom(9000)
                answer = answer_for(packet, self._host, self._ip)
                if answer:
                    # To everyone, as every device on the Wi-Fi may keep it.
                    self._socket.sendto(answer, (GROUP, PORT))
            except OSError:
                time.sleep(.2)  # closed, or the network is gone for a moment

    def close(self):
        self._socket.close()


class MdnsAdvertiser:
    def __init__(self, host_label: str, port: int, ip: str):
        self.host_label = host_label.strip().lower()
        self.port = int(port)
        self.ip = ip
        self.zeroconf: Optional[Zeroconf] = None
        self.service_info: Optional[ServiceInfo] = None
        self.name_answers: Optional[NameAnswers] = None

    @property
    def host(self) -> str:
        return f'{self.host_label}.local'

    def start(self):
        if self.zeroconf is not None:
            return
        if self.host_label == '':
            raise ValueError('host_label cannot be empty')
        address = socket.inet_aton(self.ip)
        self.zeroconf = Zeroconf(ip_version=IPVersion.V4Only)
        self.service_info = ServiceInfo(
            type_='_http._tcp.local.',
            name=f'AirDrop-{self.host_label}._http._tcp.local.',
            addresses=[address],
            port=self.port,
            properties={'device_id': self.host_label},
            server=f'{self.host}.',
        )
        self.zeroconf.register_service(self.service_info, allow_name_change=False)
        try:
            self.name_answers = NameAnswers(self.host, self.ip)
        except OSError as e:
            logging.warning('The page may open slowly on phones, as port %s is not free: %s', PORT, e)

    def stop(self):
        if self.name_answers is not None:
            self.name_answers.close()
            self.name_answers = None
        if self.zeroconf is None:
            return
        try:
            if self.service_info is not None:
                self.zeroconf.unregister_service(self.service_info)
        finally:
            self.zeroconf.close()
            self.zeroconf = None
            self.service_info = None
