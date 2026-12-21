"""Optional ClamAV scanning for uploaded resumes (INSTREAM protocol).

Disabled unless CLAMAV_HOST is set. When configured, uploads are scanned
before processing; CLAMAV_REQUIRED=true fails closed if the scanner is
unreachable. Unit-tested against a fake clamd socket; not live-verified
until run against a real ClamAV service.
"""

import logging
import socket
import struct

from app.core.config import get_settings

logger = logging.getLogger("skillbridge.antivirus")


class InfectedFileError(ValueError):
    pass


def scan_bytes(data: bytes, *, host: str | None = None, port: int | None = None, connector=None) -> str:
    """Return 'clean', 'infected', or 'unavailable'."""
    settings = get_settings()
    host = host if host is not None else settings.clamav_host
    port = port if port is not None else settings.clamav_port
    if not host:
        return "unavailable"
    try:
        sock = connector(host, port) if connector else socket.create_connection((host, port), timeout=10)
        with sock:
            sock.sendall(b"zINSTREAM\0")
            for offset in range(0, len(data), 8192):
                chunk = data[offset : offset + 8192]
                sock.sendall(struct.pack("!I", len(chunk)) + chunk)
            sock.sendall(struct.pack("!I", 0))
            response = b""
            while True:
                part = sock.recv(4096)
                if not part:
                    break
                response += part
        text = response.decode(errors="replace")
        if "FOUND" in text:
            logger.warning("ClamAV flagged upload: %s", text.strip())
            return "infected"
        if "OK" in text:
            return "clean"
        logger.warning("Unexpected ClamAV response: %s", text.strip()[:200])
        return "unavailable"
    except OSError as exc:
        logger.warning("ClamAV unreachable: %s", exc)
        return "unavailable"


def enforce_scan(data: bytes) -> None:
    """Raise InfectedFileError for infected files; fail closed when required."""
    settings = get_settings()
    if not settings.clamav_host:
        return
    result = scan_bytes(data)
    if result == "infected":
        raise InfectedFileError("This file was flagged by antivirus scanning")
    if result == "unavailable" and settings.clamav_required:
        raise InfectedFileError("Antivirus scanning is unavailable; upload rejected")
