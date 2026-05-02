import socket
import sys

from reliable_udp import ReliableUDPConnection

HOST = "127.0.0.1"
PORT = 7654


def build_get(path: str, host: str) -> bytes:
	lines = [
		f"GET {path} HTTP/1.0",
		f"Host: {host}",
		"Connection: close",
		"",
		"",
	]
	return "\r\n".join(lines).encode("iso-8859-1")


def build_post(path: str, host: str, body: bytes) -> bytes:
	lines = [
		f"POST {path} HTTP/1.0",
		f"Host: {host}",
		"Content-Type: text/plain",
		f"Content-Length: {len(body)}",
		"Connection: close",
		"",
		"",
	]
	return "\r\n".join(lines).encode("iso-8859-1") + body


def run_client(method: str, path: str, body: bytes = b"") -> None:
	sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
	conn = ReliableUDPConnection(sock, (HOST, PORT))
	conn.handshake_client()
	if method == "GET":
		request = build_get(path, HOST)
	else:
		request = build_post(path, HOST, body)
	conn.send_message(request, end=True)
	response = conn.recv_message()
	print(response.decode("iso-8859-1"))


if __name__ == "__main__":
	if len(sys.argv) < 3:
		print("Usage: python client.py GET /path")
		print("Usage: python client.py POST /path 'body text'")
		raise SystemExit(1)
	method = sys.argv[1].upper()
	path = sys.argv[2]
	payload = sys.argv[3].encode("utf-8") if len(sys.argv) > 3 else b""
	run_client(method, path, payload)
