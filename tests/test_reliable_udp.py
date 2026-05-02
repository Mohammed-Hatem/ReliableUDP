import queue
import socket
import threading
import unittest

from reliable_udp import MAX_PAYLOAD, ReliableUDPConnection, build_packet, parse_packet


def _server_worker(server_sock: socket.socket, results: queue.Queue, response: bytes) -> None:
    try:
        conn = ReliableUDPConnection.accept(server_sock, loss_rate=0.0, corruption_rate=0.0)
        data = conn.recv_message()
        results.put(("data", data))
        conn.send_message(response, end=True)
    except Exception as exc:
        results.put(("error", exc))
    finally:
        server_sock.close()


class TestReliableUdpPackets(unittest.TestCase):
    def test_roundtrip_packet(self):
        payload = b"hello"
        packet = build_packet(1, 0, 0x08, payload)
        parsed = parse_packet(packet)
        self.assertIsNotNone(parsed)
        seq, ack, flags, out = parsed
        self.assertEqual(seq, 1)
        self.assertEqual(ack, 0)
        self.assertEqual(flags, 0x08)
        self.assertEqual(out, payload)

    def test_checksum_detection(self):
        payload = b"data"
        packet = build_packet(0, 0, 0x08, payload)
        corrupted = packet[:-1] + bytes([packet[-1] ^ 0xFF])
        self.assertIsNone(parse_packet(corrupted))


class TestReliableUdpConnection(unittest.TestCase):
    def _run_roundtrip(self, payload: bytes, response: bytes) -> None:
        server_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        server_sock.bind(("127.0.0.1", 0))
        server_addr = server_sock.getsockname()
        results = queue.Queue()
        thread = threading.Thread(
            target=_server_worker,
            args=(server_sock, results, response),
            daemon=True,
        )
        thread.start()

        client_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            conn = ReliableUDPConnection(client_sock, server_addr, loss_rate=0.0, corruption_rate=0.0)
            conn.handshake_client()
            conn.send_message(payload, end=True)
            reply = conn.recv_message()
        finally:
            client_sock.close()

        kind, value = results.get(timeout=2.0)
        if kind == "error":
            raise value
        self.assertEqual(value, payload)
        self.assertEqual(reply, response)

        thread.join(timeout=2.0)
        if thread.is_alive():
            self.fail("server thread did not finish")

    def test_small_message_roundtrip(self):
        self._run_roundtrip(b"ping", b"pong")

    def test_large_message_roundtrip(self):
        payload = b"a" * (MAX_PAYLOAD * 2 + 123)
        response = b"ok"
        self._run_roundtrip(payload, response)


if __name__ == "__main__":
    unittest.main()