import os
import socket

from reliable_udp import ReliableUDPConnection

HOST = "0.0.0.0"
PORT = 7654
ROOT_DIR = "www"


def _content_type(path: str) -> str:
    if path.endswith(".html"):
        return "text/html"
    if path.endswith(".txt"):
        return "text/plain"
    if path.endswith(".json"):
        return "application/json"
    if path.endswith(".png"):
        return "image/png"
    if path.endswith(".jpg") or path.endswith(".jpeg"):
        return "image/jpeg"
    return "application/octet-stream"


def parse_http_request(raw: bytes):
    text = raw.decode("iso-8859-1")
    header_text, _, body_text = text.partition("\r\n\r\n")
    lines = header_text.split("\r\n")
    request_line = lines[0]
    method, path, version = request_line.split(" ", 2)
    headers = {}
    for line in lines[1:]:
        if not line:
            continue
        name, value = line.split(":", 1)
        headers[name.strip().lower()] = value.strip()
    body = body_text.encode("iso-8859-1")
    content_length = int(headers.get("content-length", "0"))
    if content_length:
        body = body[:content_length]
    return method.upper(), path, version, headers, body


def build_http_response(status_code: int, body: bytes, headers: dict) -> bytes:
    reason = {200: "OK", 404: "NOT FOUND"}.get(status_code, "OK")
    response_lines = [f"HTTP/1.0 {status_code} {reason}"]
    headers = headers.copy()
    headers["Content-Length"] = str(len(body))
    headers.setdefault("Connection", "close")
    for name, value in headers.items():
        response_lines.append(f"{name}: {value}")
    response_lines.append("")
    response_lines.append("")
    return "\r\n".join(response_lines).encode("iso-8859-1") + body


def handle_request(raw_request: bytes) -> bytes:
    method, path, _, _, body = parse_http_request(raw_request)
    if path == "/":
        path = "/index.html"
    if method == "GET":
        safe_path = os.path.normpath(path.lstrip("/"))
        file_path = os.path.join(ROOT_DIR, safe_path)
        if not os.path.isfile(file_path):
            return build_http_response(
                404,
                b"Not Found",
                {"Content-Type": "text/plain"},
            )
        with open(file_path, "rb") as handle:
            content = handle.read()
        return build_http_response(
            200,
            content,
            {"Content-Type": _content_type(file_path)},
        )
    if method == "POST":
        response_body = b"OK\n" + body
        return build_http_response(
            200,
            response_body,
            {"Content-Type": "text/plain"},
        )
    return build_http_response(
        404,
        b"Not Found",
        {"Content-Type": "text/plain"},
    )


def run_server(loss_rate: float = 0.2, corruption_rate: float = 0.0) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((HOST, PORT))
    print(f"UDP HTTP server listening on {HOST}:{PORT}")
    while True:
        conn = ReliableUDPConnection.accept(
            sock,
            loss_rate=loss_rate,
            corruption_rate=corruption_rate,
        )
        request = conn.recv_message()
        response = handle_request(request)
        conn.send_message(response, end=True)


if __name__ == "__main__":
    os.makedirs(ROOT_DIR, exist_ok=True)
    run_server(loss_rate=0.0, corruption_rate=0.0)