"""7.0.0: own pictures for the background are kept, shown and taken away again; nothing else gets in."""

from __future__ import annotations

import importlib

import pytest
from osone_orchestrator import backgrounds as B

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 40
SKY = ["#aabbcc", "#112233", "#445566"]


def test_a_picture_is_kept_and_only_the_copy_goes(tmp_path):
    own = tmp_path / "Urlaub.png"
    own.write_bytes(PNG)
    made = B.BackgroundStore(tmp_path / "state").add(own.read_bytes(), "Urlaub  am\nMeer.png", SKY)
    assert made["ok"] and made["item"]["name"] == "Urlaub am Meer.png"
    after = B.BackgroundStore(tmp_path / "state")  # as after a restart
    assert [i["sky"] for i in after.items()] == [SKY]
    path, kind = after.find(made["item"]["id"])
    assert path.read_bytes() == PNG and kind == "image/png"
    assert after.remove(made["item"]["id"]) and not after.remove(made["item"]["id"])
    assert after.items() == [] and not path.exists() and own.exists()


@pytest.mark.parametrize("data", [b"", b"<svg onload='x'></svg>", b"GIF89a" + b"x" * 20, b"%PDF-1.7", b"RIFF1234WAVE"])
def test_what_is_no_picture_is_refused(tmp_path, data):
    assert "kein Bild" in B.BackgroundStore(tmp_path).add(data, "bild.jpg", SKY)["message"]


def test_a_broken_list_and_a_strange_name_do_no_harm(tmp_path):
    store = B.BackgroundStore(tmp_path)
    assert not store.add(PNG, "a", ["rot", "#112233", "#445566"])["ok"]
    assert store.find("../../etc/passwd") is None and not store.remove("../liste")
    store.add(PNG, "a", SKY)
    store.index.write_text('[{"id": "../../x", "type": "png"}, 7')
    assert store.items() == [] and store.add(PNG, "b", SKY)["ok"] and len(store.items()) == 1


def test_there_is_an_end(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "MAX_PICTURES", 1)
    store = B.BackgroundStore(tmp_path)
    assert store.add(PNG, "a", SKY)["ok"] and "Entferne erst eines" in store.add(PNG, "b", SKY)["message"]


def test_over_the_line(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("OSONE_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("OSONE_CLIENT_TOKEN", "test-token")
    import osone_orchestrator.app as app_module

    importlib.reload(app_module)
    c = TestClient(app_module.app, headers={"Authorization": "Bearer test-token"})
    head = {"X-Name": "M%C3%BChle.png", "X-Sky": ",".join(SKY)}
    made = c.post("/osone/local/backgrounds", content=PNG, headers=head).json()
    assert made["item"]["name"] == "Mühle.png"
    where = f"/osone/local/backgrounds/{made['item']['id']}"
    got = c.get(where)
    assert got.content == PNG and got.headers["content-type"] == "image/png"
    assert TestClient(app_module.app).get(where).status_code == 401
    assert not c.post("/osone/local/backgrounds", content=PNG).json()["ok"]
    monkeypatch.setattr(app_module.backgrounds, "MAX_BYTES", 20)
    assert "40 MB" in c.post("/osone/local/backgrounds", content=PNG, headers=head).json()["message"]
    assert c.delete(where).json()["ok"] and c.get(where).status_code == 404
