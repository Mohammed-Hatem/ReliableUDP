# Reliable UDP HTTP

A small UDP-based HTTP-like client/server that uses a simple reliable UDP transport with retransmissions and ACKs. It is built entirely on the Python standard library.

## Features
- Reliable UDP transport with sequence numbers, ACKs, and CRC32 checksums
- Basic HTTP/1.0-style GET/POST over UDP
- Simple test suite for packet parsing and end-to-end messaging

## Requirements
- Python 3.9+

## How It Works
The transport is a stop-and-wait protocol:

1. Client and server perform a SYN/SYN-ACK/ACK handshake.
2. Each DATA segment is sent with a sequence number and must be ACKed.
3. A FIN signals the end of a message.
4. A CRC32 checksum is used to detect corruption.

### Packet Format
Header layout (network byte order):

```
seq(1) | ack(1) | flags(1) | length(2) | checksum(4)
```

Flags:
- SYN (0x01)
- ACK (0x02)
- FIN (0x04)
- DATA (0x08)

## Quick Start
Start the server:

```bash
python server.py
```

Make a request from another terminal:

```bash
python client.py GET /
```

POST a payload:

```bash
python client.py POST / "hello"
```

## Configuration Notes
- `reliable_udp.py` defines constants such as `MAX_PAYLOAD`, `DEFAULT_TIMEOUT`, and `MAX_RETRIES`.
- The server accepts optional `loss_rate` and `corruption_rate` arguments for testing reliability.

## HTTP Behavior
- `GET /` maps to `www/index.html`.
- Files are served from the `www/` directory with a minimal content-type map.
- `POST` returns `OK\n` followed by the request body.

## Tests

```bash
python -m unittest -v
```

The suite includes:
- Packet round-trip and checksum validation
- End-to-end client/server message exchange

## Limitations
- Single request per connection (no keep-alive).
- No concurrency or request pipelining.
- Minimal HTTP parsing (sufficient for this demo).

## Project Layout
- client.py: UDP HTTP client
- server.py: UDP HTTP server
- reliable_udp.py: Reliable UDP transport implementation
- tests/: unit and integration tests
- www/: static files served by the server
