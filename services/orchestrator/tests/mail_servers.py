"""Small IMAP and SMTP servers for the tests: real sockets, real TLS, on this computer only."""

from __future__ import annotations

import base64
import re
import socketserver
import ssl
import subprocess
import threading
from pathlib import Path

USER, PASSWORD = "ich@beispiel.example", "geheim"


def certificate(tmp: Path) -> tuple[Path, Path]:
    key, cert = tmp / "key.pem", tmp / "cert.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out", str(cert), "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"], check=True, capture_output=True)  # noqa: S603, S607  # fmt: skip
    return key, cert


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, handler: type, key: Path, cert: Path) -> None:
        super().__init__(("127.0.0.1", 0), handler)
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ctx.load_cert_chain(cert, key)
        self.port = self.server_address[1]
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def finish_request(self, request, client_address):  # noqa: ANN001
        super().finish_request(self.ctx.wrap_socket(request, server_side=True), client_address)

    def handle_error(self, request, client_address):  # noqa: ANN001
        pass


class Imap(_Server):
    def __init__(self, key: Path, cert: Path, capabilities: str = "IMAP4rev1 MOVE UIDPLUS") -> None:
        self.caps = capabilities
        self.boxes: dict[str, list[dict]] = {"INBOX": [], "Entw&APw-rfe": [], "Gesendet": [], "Papierkorb": []}
        self.next = 100
        self.log: list[str] = []
        self.drop = 0  # let go of the connection at the next so many commands
        super().__init__(_Imap, key, cert)

    def put(self, box: str, raw: bytes, *flags: str) -> int:
        self.next += 1
        self.boxes[box].append({"uid": self.next, "raw": raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"), "flags": set(flags)})
        return self.next


class _Imap(socketserver.StreamRequestHandler):
    def say(self, line: str | bytes) -> None:
        self.wfile.write((line if isinstance(line, bytes) else line.encode()) + b"\r\n")

    def line(self) -> str:
        raw = self.rfile.readline()
        if not raw:
            raise ConnectionError
        out = raw.rstrip(b"\r\n")
        while m := re.search(rb"\{(\d+)\}$", out):
            self.say("+ go")
            self.literal = self.rfile.read(int(m[1]))
            out = out[: m.start()] + b"<literal>" + self.rfile.readline().rstrip(b"\r\n")
        return out.decode()

    def handle(self) -> None:
        s: Imap = self.server
        self.say("* OK bereit")
        box: list[dict] = []
        while True:
            try:
                tag, _, rest = self.line().partition(" ")
            except (ConnectionError, OSError):
                return
            s.log.append(rest)
            if s.drop and not rest.startswith(("LOGIN", "CAPABILITY")):
                s.drop -= 1
                return
            word = rest.split(" ")
            cmd = word[0].upper()
            sub = word[1].upper() if cmd == "UID" else ""
            args = rest.split(" ", 2)[2] if sub else rest.partition(" ")[2]
            names = [n.strip('"') for n in re.findall(r'"[^"]*"|[^\s"]+', args)]
            done = "OK fertig"
            if cmd == "CAPABILITY":
                self.say(f"* CAPABILITY {s.caps}")
            elif cmd == "LOGIN":
                done = "OK drin" if names == [USER, PASSWORD] else "NO falsch"
            elif cmd == "LIST":
                for name in s.boxes:
                    attrs = "\\HasNoChildren" + (" \\Trash" if name == "Papierkorb" else "")
                    self.say(f'* LIST ({attrs}) "/" "{name}"')
            elif cmd in ("SELECT", "EXAMINE"):
                if names[0] in s.boxes:
                    box = s.boxes[names[0]]
                    self.say(f"* {len(box)} EXISTS")
                    done = f"OK [READ-{'ONLY' if cmd == 'EXAMINE' else 'WRITE'}] offen"
                    writable = cmd == "SELECT"
                else:
                    done = "NO gibt es nicht"
            elif cmd == "CREATE":
                s.boxes[names[0]] = []
            elif cmd == "APPEND":
                s.put(names[0], self.literal, "\\Seen")
            elif sub == "SEARCH":
                hits = [m for m in box if "\\Deleted" not in m["flags"]]
                if "UNSEEN" in args:
                    hits = [m for m in hits if "\\Seen" not in m["flags"]]
                if "FLAGGED" in args:
                    hits = [m for m in hits if "\\Flagged" in m["flags"]]
                if "TEXT" in args:
                    hits = [m for m in hits if self.literal.lower() in m["raw"].lower()]
                self.say("* SEARCH " + " ".join(str(m["uid"]) for m in hits))
            elif sub == "FETCH":
                wanted = {int(n) for n in names[0].split(",")}
                for n, m in enumerate(box, 1):
                    if m["uid"] not in wanted:
                        continue
                    if "RFC822.SIZE" in args:
                        self.say(f"* {n} FETCH (UID {m['uid']} RFC822.SIZE {len(m['raw'])})")
                        continue
                    cut = re.search(r"<0\.(\d+)>", args)
                    raw = m["raw"][: int(cut[1])] if cut else m["raw"]
                    head = f'* {n} FETCH (UID {m["uid"]} FLAGS ({" ".join(sorted(m["flags"]))}) INTERNALDATE "23-Dec-2026 08:00:00 +0100" BODY[]{"<0>" if cut else ""} {{{len(raw)}}}\r\n'
                    self.wfile.write(head.encode() + raw + b")\r\n")
            elif sub in ("STORE", "MOVE", "COPY", "EXPUNGE"):
                assert writable
                m = next((m for m in box if m["uid"] == int(names[0])), None)
                if m is None:
                    done = "NO gibt es nicht"
                elif sub == "STORE":
                    flags = set(re.findall(r"\\\w+", args))
                    m["flags"] = m["flags"] | flags if "+FLAGS" in args else m["flags"] - flags
                elif sub == "EXPUNGE":
                    box.remove(m)
                else:
                    s.put(names[1], m["raw"], *m["flags"])
                    if sub == "MOVE":
                        box.remove(m)
            elif cmd == "LOGOUT":
                self.say("* BYE")
                self.say(f"{tag} OK")
                return
            elif cmd != "NOOP":
                done = "BAD kenne ich nicht"
            self.say(f"{tag} {done}")


class Smtp(_Server):
    def __init__(self, key: Path, cert: Path) -> None:
        self.mails: list[tuple[str, list[str], bytes]] = []
        self.cut = False
        super().__init__(_Smtp, key, cert)


class _Smtp(socketserver.StreamRequestHandler):
    def say(self, line: str) -> None:
        self.wfile.write(line.encode() + b"\r\n")

    def handle(self) -> None:
        s: Smtp = self.server
        self.say("220 bereit")
        sender, to = "", []
        while raw := self.rfile.readline():
            line = raw.decode().strip()
            cmd = line[:4].upper()
            if cmd in ("EHLO", "HELO"):
                self.say("250-localhost")
                self.say("250 AUTH PLAIN")
            elif cmd == "AUTH":
                got = base64.b64decode(line.split()[2]).decode().split("\0")[1:]
                self.say("235 drin" if got == [USER, PASSWORD] else "535 falsch")
            elif cmd == "MAIL":
                sender, to = line[10:].strip("<>").split(">")[0], []
                self.say("250 gut")
            elif cmd == "RCPT":
                address = line[8:].strip("<>")
                if address.startswith("weg@"):
                    self.say("550 unbekannt")
                else:
                    to.append(address)
                    self.say("250 gut")
            elif cmd == "DATA":
                self.say("354 los")
                data = b""
                while (part := self.rfile.readline()) != b".\r\n":
                    data += part[1:] if part.startswith(b"..") else part
                s.mails.append((sender, to, data))
                if s.cut:
                    return
                self.say("250 angenommen")
            elif cmd == "QUIT":
                self.say("221 bis bald")
                return
            else:
                self.say("250 gut")
