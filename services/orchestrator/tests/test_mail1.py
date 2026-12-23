"""MAIL-1 in OSone, tried against small servers with real sockets and TLS."""

from __future__ import annotations

import base64
import email
import email.policy
import json
import os
import stat

import mail_servers as S
import pytest

from osone_orchestrator import mail1 as M

PLAIN = """From: =?utf-8?q?J=C3=BCrgen_Wei=C3=9F?= <juergen@beispiel.example>
To: Ich <ich@beispiel.example>, Mira <mira@beispiel.example>
Cc: paul@beispiel.example
Subject: =?utf-8?q?Gr=C3=BC=C3=9Fe?=
Date: Wed, 23 Dec 2026 08:41:00 +0100
Message-ID: <eins@beispiel.example>
Content-Type: text/plain; charset=utf-8

Hallo,
der Zug fährt um neun.
""".encode()

HTML = """From: laden@beispiel.example
To: ich@beispiel.example
Subject: Neu im Laden
Date: Tue, 22 Dec 2026 10:00:00 +0100
Message-ID: <zwei@beispiel.example>
MIME-Version: 1.0
Content-Type: multipart/mixed; boundary=A

--A
Content-Type: multipart/related; boundary=B

--B
Content-Type: text/html; charset=utf-8

<html><head><meta http-equiv="refresh" content="0;url=https://boese.example/"><script>alert(1)</script><style>p{color:red;background:url(https://zaehler.example/a.png)}</style></head>
<body onload="alert(2)"><p style="color:blue;position:fixed">Guten <b>Tag</b></p><a href="https://laden.example/neu" onclick="x()">Mehr</a><a href="javascript:x()">nein</a>
<img src="cid:bild1"><img src="https://zaehler.example/pixel.gif" width=1><form action="https://boese.example"><input name=pw></form><iframe src="https://boese.example"></iframe></body></html>
--B
Content-Type: image/png
Content-ID: <bild1>
Content-Transfer-Encoding: base64

iVBORw0KGgo=
--B--
--A
Content-Type: application/pdf; name="../../Rechnung.pdf"
Content-Disposition: attachment; filename="../../Rechnung.pdf"
Content-Transfer-Encoding: base64

JVBERi0=
--A--
""".encode()


@pytest.fixture(scope="module")
def cert(tmp_path_factory):
    return S.certificate(tmp_path_factory.mktemp("cert"))


@pytest.fixture
def desk(tmp_path, cert, monkeypatch):
    key, crt = cert
    imap, smtp = S.Imap(key, crt), S.Smtp(key, crt)
    ring: dict[str, str] = {}

    def keyring(what, *args, secret=None):
        ident = args[args.index("username") + 1]
        if what == "store":
            ring[ident] = secret
        elif what == "clear":
            ring.pop(ident, None)
        return ident in ring, ring.get(ident, "")

    monkeypatch.setattr(M, "_keyring", keyring)
    monkeypatch.setattr(M, "running", lambda: False)
    real = M._tls
    monkeypatch.setattr(M, "_tls", lambda acc: real({**acc, "_cafile": str(crt)}))
    d = M.Mail1(tmp_path / "state", lambda: tmp_path / "Dokumente" / "Mail-1", M.Accounts(tmp_path / "config" / "config.json"))
    d.imap, d.smtp, d.ring, d.tmp = imap, smtp, ring, tmp_path
    d.data = {"name": "Privat", "email": S.USER, "user": S.USER, "imap_host": "localhost", "imap_port": imap.port, "smtp_host": "localhost", "smtp_port": smtp.port,
              "imap_security": "Tls", "smtp_security": "Tls", "signature": "Viele Grüße\nIch"}  # fmt: skip
    yield d
    for ident in list(d._boxes):
        d._boxes[ident][1].close()
    for server in (imap, smtp):
        server.shutdown()
        server.server_close()


@pytest.fixture
def ready(desk):
    desk.first = desk.imap.put("INBOX", PLAIN)
    desk.second = desk.imap.put("INBOX", HTML, "\\Seen")
    desk.account = desk.save_account(desk.data, S.PASSWORD)["accounts"][0]["id"]
    return desk


def test_an_account_is_tried_first_and_its_password_stays_in_the_keyring(desk):
    with pytest.raises(M.MailError, match="abgelehnt"):
        desk.save_account(desk.data, "falsch")
    assert not desk.configured() and not desk.ring
    desk.accounts.write({"accounts": [], "load_remote_images": False, "neu_in_mail1": 7})
    out = desk.save_account(desk.data, S.PASSWORD)
    ident = out["accounts"][0]["id"]
    assert desk.ring == {ident: S.PASSWORD} and out["accounts"][0]["keyring"]
    stored = desk.accounts.path.read_text()
    assert S.PASSWORD not in stored and S.PASSWORD not in json.dumps(out)
    assert json.loads(stored)["neu_in_mail1"] == 7  # what OSone does not know stays
    assert stat.S_IMODE(os.stat(desk.accounts.path).st_mode) == 0o600
    # Changing the signature needs no new password.
    out = desk.save_account({"id": ident, "signature": "Neu"})
    assert out["accounts"][0]["signature"] == "Neu" and len(out["accounts"]) == 1
    assert desk.remove_account(ident)["accounts"] == [] and desk.ring == {}


def test_nothing_is_written_while_mail1_is_open_and_no_connection_without_a_valid_certificate(desk, monkeypatch):
    monkeypatch.setattr(M, "running", lambda: True)
    with pytest.raises(M.MailError, match="gerade offen"):
        desk.save_account(desk.data, S.PASSWORD)
    monkeypatch.setattr(M, "running", lambda: False)
    monkeypatch.setattr(M, "_tls", lambda acc: M.ssl.create_default_context())
    with pytest.raises(M.MailError, match="Zertifikat"):
        desk.save_account(desk.data, S.PASSWORD)


def test_the_list_shows_sender_subject_preview_and_what_is_unread(ready):
    got = ready.list()
    assert [m["subject"] for m in got["items"]] == ["Grüße", "Neu im Laden"] and (got["total"], got["unread"]) == (2, 1)
    first, second = got["items"]
    assert first["from"] == "Jürgen Weiß" and first["unread"] and "Zug fährt um neun" in first["preview"] and not first["files"]
    assert second["files"] and "Guten Tag" in second["preview"] and "alert" not in second["preview"]
    assert [m["uid"] for m in ready.list(kind="unread")["items"]] == [ready.first]
    assert [m["uid"] for m in ready.list(query="fährt")["items"]] == [ready.first]
    assert ready.list(query='x" OR ALL')["items"] == []
    folders = ready.folders()["accounts"][0]["folders"]
    assert [(f["role"], f["name"]) for f in folders] == [("inbox", "Eingang"), ("drafts", "Entwürfe"), ("sent", "Gesendet"), ("trash", "Papierkorb")]


def test_a_mail_is_shown_without_anything_that_runs_or_reports_back(ready, monkeypatch):
    monkeypatch.setattr(M, "picture_from_web", lambda url: pytest.fail("a picture was fetched"))
    got = ready.read(ready.account, "INBOX", ready.second)
    page = got["html"]
    for bad in ("script", "alert", "refresh", "form", "input", "iframe", "onload", "onclick", "javascript", "zaehler", "boese", "fixed", " href="):
        assert bad not in page, bad
    assert 'data-href="https://laden.example/neu"' in page and "data:image/png;base64,iVBORw0KGgo=" in page and "color:blue" in page
    assert got["blocked"] == 2 and got["files"] == [{"n": 0, "name": "Rechnung.pdf", "size": 5, "type": "application/pdf"}]
    monkeypatch.setattr(M, "picture_from_web", lambda url: "data:image/gif;base64,AAAA")
    assert "data:image/gif;base64,AAAA" in ready.read(ready.account, "INBOX", ready.second, images=True)["html"]


def test_reading_marks_as_read_and_sorting_moves(ready):
    assert ready.read(ready.account, "INBOX", ready.first)["text"].startswith("Hallo,")
    assert ready.list()["unread"] == 0
    ready.act("seen", ready.account, "INBOX", ready.first, on=False)
    ready.act("flagged", ready.account, "INBOX", ready.first)
    assert ready.list()["unread"] == 1 and ready.list(kind="flagged")["items"][0]["uid"] == ready.first
    assert ready.act("archive", ready.account, "INBOX", ready.first)["message"] == "Verschoben nach „Archiv“."
    assert ready.act("trash", ready.account, "INBOX", ready.second)["message"] == "Verschoben nach „Papierkorb“."
    boxes = ready.imap.boxes
    assert len(boxes["Archiv"]) == 1 and len(boxes["Papierkorb"]) == 1 and boxes["INBOX"] == []
    with pytest.raises(M.MailError, match="schon im Papierkorb"):
        ready.act("trash", ready.account, "Papierkorb", boxes["Papierkorb"][0]["uid"])


def test_a_server_that_cannot_move_loses_nothing_of_others(ready):
    ready.imap.caps = "IMAP4rev1"
    ready.imap.boxes["INBOX"][1]["flags"].add("\\Deleted")  # marked by another program
    ready._box(ready.account).close()
    ready.act("trash", ready.account, "INBOX", ready.first)
    assert len(ready.imap.boxes["INBOX"]) == 2 and len(ready.imap.boxes["Papierkorb"]) == 1
    assert ready.list()["items"] == []


def test_a_lost_connection_is_opened_again(ready):
    ready.list()
    ready.imap.drop = 1
    assert len(ready.list()["items"]) == 2


def test_an_answer_goes_out_once_with_copies_and_the_mark(ready):
    d = ready.draft("all", ready.account, "INBOX", ready.first)
    assert d["subject"] == "Re: Grüße" and d["to"] == "Jürgen Weiß <juergen@beispiel.example>"
    assert "mira@" in d["cc"] and "paul@" in d["cc"] and S.USER not in d["cc"] and "> der Zug fährt um neun." in d["quote"]
    mail = {**d, "text": "Danke, bis dann.\n.\nEnde", "ticket": "t1", "attachments": [{"name": "../Plan ä.txt", "data": base64.b64encode(b"Plan").decode()}]}
    assert ready.send(mail)["message"] == "Die Mail ist gesendet."
    sender, to, raw = ready.smtp.mails[0]
    assert sender == S.USER and len(to) == 3
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    assert msg["In-Reply-To"] == "<eins@beispiel.example>" and msg["Subject"] == "Re: Grüße" and "Jürgen Weiß" in msg["To"] and raw.split(b"\r\n\r\n")[0].isascii()
    body = msg.get_body().get_content().replace("\r\n", "\n")
    assert "Danke, bis dann.\n.\nEnde" in body and body.index("Viele Grüße") < body.index("> Hallo")
    assert [a.get_filename() for a in msg.iter_attachments()] == ["Plan ä.txt"]
    assert len(ready.imap.boxes["Gesendet"]) == 1 and "\\Answered" in ready.imap.boxes["INBOX"][0]["flags"]
    assert len(list((ready.tmp / "Dokumente/Mail-1/Gesendet").glob("*.eml"))) == 1
    with pytest.raises(M.MailError, match="schon unterwegs"):
        ready.send(mail)
    assert len(ready.smtp.mails) == 1


def test_forwarding_takes_the_attachment_along(ready):
    d = ready.draft("forward", ready.account, "INBOX", ready.second)
    assert d["subject"] == "WG: Neu im Laden" and d["files"] == ["Rechnung.pdf"] and "Guten Tag" in d["quote"]
    ready.send({**d, "to": "mira@beispiel.example", "text": "Schau mal"})
    msg = email.message_from_bytes(ready.smtp.mails[0][2], policy=email.policy.default)
    assert [a.get_content() for a in msg.iter_attachments()] == [b"%PDF-"]


def test_wrong_addresses_and_smuggled_lines_are_refused(ready):
    base = {"account": ready.account, "subject": "Hallo\r\nBcc: fremd@boese.example", "text": "x"}
    for to in ("", "keine adresse", "a@b", "x@y.de\nBcc: z"):
        with pytest.raises(M.MailError):
            ready.send({**base, "to": to})
    assert ready.smtp.mails == []
    ready.send({**base, "to": "Mira <mira@beispiel.example>; paul@beispiel.example", "bcc": "still@beispiel.example"})
    _, to, raw = ready.smtp.mails[0]
    assert to == ["mira@beispiel.example", "paul@beispiel.example", "still@beispiel.example"]
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    assert msg["Bcc"] is None and msg["Subject"] == "Hallo Bcc: fremd@boese.example" and b"still@" not in raw


def test_a_break_while_sending_says_so_and_the_same_window_cannot_send_again(ready):
    ready.smtp.cut = True
    mail = {"account": ready.account, "to": "mira@beispiel.example", "subject": "x", "text": "x", "ticket": "t9"}
    with pytest.raises(M.MailError, match="Gesendet"):
        ready.send(mail)
    with pytest.raises(M.MailError, match="schon unterwegs"):
        ready.send(mail)


def test_attachments_land_in_the_documents_folder_and_never_replace_a_file(ready):
    first = ready.save_file(ready.account, "INBOX", ready.second, 0)
    again = ready.save_file(ready.account, "INBOX", ready.second, 0)
    folder = ready.tmp / "Dokumente/Mail-1/Anhänge"
    assert sorted(p.name for p in folder.iterdir()) == ["Rechnung (2).pdf", "Rechnung.pdf"] and first["path"] != again["path"]
    assert (folder / "Rechnung.pdf").read_bytes() == b"%PDF-"


def test_folder_names_in_imaps_own_writing():
    for name in ("Entwürfe", "A & B", "日本"):
        assert M.decode_utf7(M.encode_utf7(name)) == name
    assert M.encode_utf7("Entwürfe") == "Entw&APw-rfe"
    assert M.preset("a@gmx.de")["imap_host"] == "imap.gmx.net" and M.preset("a@example.org")["smtp_host"] == "smtp.example.org"
