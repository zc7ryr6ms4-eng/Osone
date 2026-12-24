"""How well is the line to a server protected? (4.1.0)

Asks the server itself, without a login and without sending anything about the person: which TLS version comes about,
and does it take the quantum-safe key exchange X25519MLKEM768 (ML-KEM, FIPS 203, together with X25519)?

Python cannot say which key exchange was used, so the second question is put by hand: a TLS 1.3 greeting that offers
this one exchange and no other. A server that knows it asks for the missing share (HelloRetryRequest naming the
group) or answers with it; any other server ends the greeting.
"""

from __future__ import annotations

import secrets
import socket
import ssl
import struct
from typing import Any

X25519MLKEM768 = 0x11EC
RETRY = bytes.fromhex("cf21ad74e59a6111be1d8c021e65b891c2a211167abb8c5e079e09e2c8a8339c")


def tls_context(cafile: str | None = None) -> ssl.SSLContext:
    """For every connection that carries a password: the certificate is checked, nothing below TLS 1.2."""
    ctx = ssl.create_default_context(cafile=cafile)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    return ctx


def offers_quantum_safe() -> bool:
    """Does this program offer the quantum-safe exchange by itself? OpenSSL does from 3.5 on."""
    return ssl.OPENSSL_VERSION_INFO[:2] >= (3, 5)


def _ext(kind: int, body: bytes) -> bytes:
    return struct.pack(">HH", kind, len(body)) + body


def hello(host: str) -> bytes:
    name = host.encode("idna")
    sni = struct.pack(">HBH", len(name) + 3, 0, len(name)) + name
    sigs = b"".join(struct.pack(">H", s) for s in (0x0403, 0x0804, 0x0401, 0x0503, 0x0805, 0x0501, 0x0806, 0x0601, 0x0807))
    exts = (
        _ext(0, sni)
        + _ext(10, struct.pack(">HH", 2, X25519MLKEM768))
        + _ext(13, struct.pack(">H", len(sigs)) + sigs)
        + _ext(43, b"\x02\x03\x04")
        + _ext(51, b"\x00\x00")
    )
    body = b"\x03\x03" + secrets.token_bytes(32) + b"\x20" + secrets.token_bytes(32) + b"\x00\x06\x13\x01\x13\x02\x13\x03" + b"\x01\x00"
    body += struct.pack(">H", len(exts)) + exts
    shake = b"\x01" + len(body).to_bytes(3, "big") + body
    return b"\x16\x03\x01" + struct.pack(">H", len(shake)) + shake


def _exact(sock: socket.socket, n: int) -> bytes:
    out = b""
    while len(out) < n:
        got = sock.recv(n - len(out))
        if not got:
            raise OSError("closed")
        out += got
    return out


def names_group(sock: socket.socket) -> bool | None:
    """The server's answer to `hello`: True, False (it ended the greeting), None (not understood)."""
    kind, _version, size = struct.unpack(">BHH", _exact(sock, 5))
    body = _exact(sock, min(size, 16384))
    if kind == 21:
        return False
    if kind != 22 or len(body) < 40 or body[0] != 2:
        return None
    at = 4 + 2 + 32
    at += 1 + body[at] + 2 + 1
    end = at + 2 + struct.unpack(">H", body[at : at + 2])[0]
    at += 2
    while at + 4 <= min(end, len(body)):
        ext, length = struct.unpack(">HH", body[at : at + 4])
        if ext == 51 and length >= 2:
            return struct.unpack(">H", body[at + 4 : at + 6])[0] == X25519MLKEM768
        at += 4 + length
    return False


def _line(sock: socket.socket) -> bytes:
    out = b""
    while not out.endswith(b"\n") and len(out) < 2000:
        out += _exact(sock, 1)
    return out


def _start_tls(sock: socket.socket, how: str) -> None:
    if how == "imap":
        _line(sock)
        sock.sendall(b"a1 STARTTLS\r\n")
        while not (got := _line(sock)).startswith(b"a1 "):
            pass
        if not got.upper().startswith(b"A1 OK"):
            raise OSError("no STARTTLS")
        return

    def reply() -> bytes:
        while (got := _line(sock))[3:4] == b"-":
            pass
        return got

    reply()
    sock.sendall(b"EHLO localhost\r\n")
    reply()
    sock.sendall(b"STARTTLS\r\n")
    if not reply().startswith(b"220"):
        raise OSError("no STARTTLS")


def check(host: str, port: int, how: str = "", *, cafile: str | None = None, timeout: float = 8.0) -> dict[str, Any]:
    """{ok, tls, quantum: True|False|None, words}. `how`: "" for TLS from the first byte, "imap" or "smtp" for STARTTLS.
    Blocking; call it from a thread."""
    out: dict[str, Any] = {"host": host, "ok": False, "tls": "", "quantum": None}
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            if how:
                _start_tls(sock, how)
            with tls_context(cafile).wrap_socket(sock, server_hostname=host) as tls:
                out.update(ok=True, tls=str(tls.version() or "").replace("TLSv", "TLS "))
    except ssl.SSLCertVerificationError:
        return {**out, "words": "Das Zertifikat des Servers stimmt nicht. OSone schickt ihm kein Passwort."}
    except (OSError, ValueError):
        return {**out, "words": "Der Server ist nicht erreichbar."}
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            if how:
                _start_tls(sock, how)
            sock.sendall(hello(host))
            out["quantum"] = names_group(sock)
    except ConnectionResetError:
        out["quantum"] = False
    except (OSError, ValueError, IndexError, struct.error):
        out["quantum"] = None
    return {**out, "words": words(out)}


def words(got: dict[str, Any]) -> str:
    head = f"Verschlüsselt mit {got['tls']}."
    if got["quantum"] is None:
        return f"{head} Ob der Anbieter den quantensicheren Schlüsseltausch kann, ließ sich nicht feststellen."
    if not got["quantum"]:
        return f"{head} Den quantensicheren Schlüsseltausch kann dieser Anbieter noch nicht."
    if not offers_quantum_safe():
        return f"{head} Der Anbieter kann den quantensicheren Schlüsseltausch, dieses OSone noch nicht."
    return f"{head} Quantensicherer Schlüsseltausch wird unterstützt."
