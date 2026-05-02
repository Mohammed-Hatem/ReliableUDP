import random
import socket
import struct
import zlib

SYN = 0x01
ACK = 0x02
FIN = 0x04
DATA = 0x08

HEADER_FORMAT = "!BBBHI"
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)
MAX_PAYLOAD = 900
DEFAULT_TIMEOUT = 0.4
MAX_RETRIES = 12
MAX_PACKET = HEADER_SIZE + MAX_PAYLOAD + 64


def build_packet(seq: int, ack: int, flags: int, payload: bytes) -> bytes:
    payload = payload or b""
    length = len(payload)
    header_wo_checksum = struct.pack("!BBBH", seq, ack, flags, length)
    checksum = zlib.crc32(header_wo_checksum + payload) & 0xFFFFFFFF #circular redundacy check
    return struct.pack(HEADER_FORMAT, seq, ack, flags, length, checksum) + payload


def parse_packet(packet: bytes):
    if len(packet) < HEADER_SIZE:
        return None
    seq, ack, flags, length, checksum = struct.unpack(HEADER_FORMAT, packet[:HEADER_SIZE])
    payload = packet[HEADER_SIZE:]
    if length != len(payload):
        return None
    header_wo_checksum = struct.pack("!BBBH", seq, ack, flags, length)
    if (zlib.crc32(header_wo_checksum + payload) & 0xFFFFFFFF) != checksum:
        return None
    return seq, ack, flags, payload


_DEFAULT_TIMEOUT = object()


class ReliableUDPConnection:
    def __init__(
        self,
        sock: socket.socket,
        peer_addr=None,
        *,
        loss_rate: float = 0.2,
        corruption_rate: float = 0.0,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.sock = sock
        self.peer_addr = peer_addr
        self.loss_rate = loss_rate
        self.corruption_rate = corruption_rate
        self.timeout = timeout
        self.send_seq = 0
        self.expected_seq = 0

    def _maybe_drop(self) -> bool:
        return random.random() < self.loss_rate

    def _maybe_corrupt(self, packet: bytes) -> bytes:
        if not packet or random.random() >= self.corruption_rate:
            return packet
        i = random.randrange(len(packet))
        b = packet[i] ^ 0xFF
        return packet[:i] + bytes([b]) + packet[i + 1 :]

    def _send_raw(self, packet: bytes) -> None:
        if self.peer_addr is None:
            raise RuntimeError("peer address not set")
        if self._maybe_drop():
            return
        self.sock.sendto(self._maybe_corrupt(packet), self.peer_addr)

    def _recv_valid(self, timeout=_DEFAULT_TIMEOUT):
        previous_timeout = self.sock.gettimeout()
        if timeout is _DEFAULT_TIMEOUT:
            timeout = self.timeout
        self.sock.settimeout(timeout)
        try:
            while True:
                packet, addr = self.sock.recvfrom(MAX_PACKET)
                parsed = parse_packet(packet)
                if parsed is None:
                    continue
                if self.peer_addr is None:
                    self.peer_addr = addr
                if addr != self.peer_addr:
                    continue
                return parsed
        finally:
            self.sock.settimeout(previous_timeout)

    def _send_and_wait_ack(self, seq: int, flags: int, payload: bytes) -> None:
        packet = build_packet(seq, 0, flags, payload)
        ack_expected = (seq + 1) & 0xFF
        for _ in range(MAX_RETRIES):
            self._send_raw(packet)
            try:
                rx_seq, rx_ack, rx_flags, _ = self._recv_valid()
            except socket.timeout:
                continue
            if (rx_flags & ACK) and rx_ack == ack_expected:
                return
            if rx_flags & FIN:
                self._send_raw(build_packet(self.send_seq, (rx_seq + 1) & 0xFF, ACK, b""))
        raise TimeoutError("ACK not received")

    def handshake_client(self) -> None:
        for _ in range(MAX_RETRIES):
            syn = build_packet(self.send_seq, 0, SYN, b"")
            self._send_raw(syn)
            try:
                rx_seq, rx_ack, rx_flags, _ = self._recv_valid()
            except socket.timeout:
                continue
            if (rx_flags & SYN) and (rx_flags & ACK) and rx_ack == ((self.send_seq + 1) & 0xFF):
                self.send_seq = (self.send_seq + 1) & 0xFF
                self.expected_seq = (rx_seq + 1) & 0xFF
                self._send_raw(build_packet(self.send_seq, self.expected_seq, ACK, b""))
                return
        raise TimeoutError("handshake failed")

    @classmethod
    def accept(cls, sock: socket.socket, *, loss_rate: float = 0.0, corruption_rate: float = 0.0):
        conn = cls(sock, None, loss_rate=loss_rate, corruption_rate=corruption_rate)
        while True:
            packet, addr = sock.recvfrom(MAX_PACKET)
            parsed = parse_packet(packet)
            if parsed is None:
                continue
            seq, _, flags, _ = parsed
            if not (flags & SYN):
                continue
            conn.peer_addr = addr
            conn.expected_seq = (seq + 1) & 0xFF
            synack = build_packet(conn.send_seq, conn.expected_seq, SYN | ACK, b"")
            for _ in range(MAX_RETRIES):
                conn._send_raw(synack)
                try:
                    rx_seq, rx_ack, rx_flags, _ = conn._recv_valid()
                except socket.timeout:
                    continue
                if (rx_flags & ACK) and rx_ack == ((conn.send_seq + 1) & 0xFF):
                    conn.send_seq = (conn.send_seq + 1) & 0xFF
                    conn.expected_seq = rx_seq
                    return conn
            raise TimeoutError("accept handshake failed")

    def send_message(self, data: bytes, end: bool = True) -> None:
        offset = 0
        while offset < len(data):
            chunk = data[offset : offset + MAX_PAYLOAD]
            self._send_and_wait_ack(self.send_seq, DATA, chunk)
            self.send_seq = (self.send_seq + 1) & 0xFF
            offset += len(chunk)
        if end:
            self._send_and_wait_ack(self.send_seq, FIN, b"")
            self.send_seq = (self.send_seq + 1) & 0xFF

    def recv_message(self) -> bytes:
        chunks = bytearray()
        while True:
            seq, _, flags, payload = self._recv_valid(timeout=None)
            if seq != self.expected_seq:
                self._send_raw(build_packet(self.send_seq, self.expected_seq, ACK, b""))
                continue
            self.expected_seq = (self.expected_seq + 1) & 0xFF
            if flags & DATA:
                chunks.extend(payload)
            self._send_raw(build_packet(self.send_seq, self.expected_seq, ACK, b""))
            if flags & FIN:
                break
        return bytes(chunks)