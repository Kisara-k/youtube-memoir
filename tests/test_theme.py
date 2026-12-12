"""Appearance endpoints over theme-kit 2 (Tooling/ui-theming DESIGN, youtube-memoir integration)."""

import json

import pytest
from fastapi.testclient import TestClient

from youtube_memoir.web.app import create_app

H = {"X-Memoir": "1"}


@pytest.fixture
def client(library):
    app = create_app(library, allowed_hosts=["testserver", "127.0.0.1"])
    with TestClient(app) as c:
        yield c


def test_defaults_follow_shared_glass_green(client, isolated_theme):
    body = client.get("/api/theme").json()
    assert body["follow"] == "shared" and body["theme"] == "glass-green" and body["mode"] == "system"
    assert {t["id"] for t in body["themes"]} >= {"glass-green", "tempo", "graphite"}
    assert body["warnings"] == [] and body["paths"]["active"] == str(isolated_theme / "shared" / "appearance.toml")


def test_stylesheet_has_etag_and_revalidates(client):
    first = client.get("/api/theme.css")
    assert first.headers["content-type"].startswith("text/css") and "--t-accent:" in first.text
    assert first.headers["cache-control"] == "no-cache"
    etag = first.headers["etag"]
    assert client.get("/api/theme.css", headers={"If-None-Match": etag}).status_code == 304
    client.put("/api/theme", headers=H, json={"mode": "dark"})
    assert client.get("/api/theme.css").headers["etag"] != etag


def test_patch_writes_only_overrides_and_keeps_hand_edits(client, isolated_theme):
    shared = isolated_theme / "shared" / "appearance.toml"
    client.put("/api/theme", headers=H, json={"mode": "dark"})
    shared.write_text(shared.read_text() + "# my note\n", encoding="utf-8")
    body = client.put("/api/theme", headers=H, json={"overrides": {"glass-green": {"accent": "#f59a5b", "radius": 12}}}).json()
    assert body["effective"]["accent"] == "#f59a5b" and body["effective"]["radius"] == 12
    text = shared.read_text()
    assert "# my note" in text and "[overrides.glass-green]" in text and 'mode = "dark"' in text


def test_follow_app_keeps_its_own_file(client, isolated_theme):
    client.put("/api/theme", headers=H, json={"follow": "app"})
    body = client.put("/api/theme", headers=H, json={"theme": "graphite"}).json()
    assert body["follow"] == "app" and body["theme"] == "graphite"
    assert body["paths"]["active"] == str(isolated_theme / "app" / "appearance.toml")
    assert not (isolated_theme / "shared" / "appearance.toml").exists()


def test_preview_returns_css_without_writing(client, isolated_theme):
    res = client.post("/api/theme/preview", headers=H, json={"overrides": {"glass-green": {"accent": "#ff00aa"}}})
    assert res.status_code == 200 and "--t-accent:" in res.text
    assert res.text != client.get("/api/theme.css").text
    assert not (isolated_theme / "shared" / "appearance.toml").exists()


def test_save_as_creates_and_selects_a_theme(client, isolated_theme):
    client.put("/api/theme", headers=H, json={"overrides": {"glass-green": {"accent": "#f59a5b"}}})
    body = client.post("/api/theme/save-as", headers=H, json={"name": "Sunset"}).json()
    assert body["theme"] == "sunset" and (isolated_theme / "shared" / "themes" / "sunset.toml").exists()
    assert body["effective"]["accent"] == "#f59a5b"


def test_invalid_input_is_rejected(client):
    assert client.put("/api/theme", headers=H, json={"mode": "dim"}).status_code == 422
    assert client.put("/api/theme", headers=H, json={"theme": "Bad Id"}).status_code == 422
    assert client.put("/api/theme", headers=H, json={"palette_add": ["red"]}).status_code == 400
    assert client.put("/api/theme", headers=H, json={"overrides": {"tempo": {"glow": 1}}}).status_code == 400
    assert client.put("/api/theme", json={"mode": "dark"}).status_code == 403  # X-Memoir required


def test_unparsable_file_is_refused_with_409(client, isolated_theme):
    shared = isolated_theme / "shared" / "appearance.toml"
    shared.parent.mkdir(parents=True, exist_ok=True)
    shared.write_text('schema = 1\nmode = "da', encoding="utf-8")
    assert any("not valid TOML" in w for w in client.get("/api/theme").json()["warnings"])
    assert client.put("/api/theme", headers=H, json={"mode": "dark"}).status_code == 409
    assert shared.read_text() == 'schema = 1\nmode = "da'


def test_palette_add_and_remove(client):
    client.put("/api/theme", headers=H, json={"palette_add": ["#AA0000", "#00aa00"]})
    body = client.put("/api/theme", headers=H, json={"palette_remove": ["#aa0000"]}).json()
    assert body["palette"] == ["#00aa00"]


def test_migrates_v1_settings_once(library, isolated_theme):
    with library.history.write() as conn:
        for key, value in (("appearance_source", "local"),
                           ("appearance_theme", {"mode": "light", "accent": "#123456", "border": "none", "radius": 4})):
            conn.execute("INSERT INTO settings(key, value) VALUES(?, ?)", (key, json.dumps(value)))
    app = create_app(library, allowed_hosts=["testserver"])
    with TestClient(app) as c:
        body = c.get("/api/theme").json()
    assert body["follow"] == "app" and body["mode"] == "light"
    assert body["effective"] == {"accent": "#123456", "surface": "#2f6f5a", "material": "glass", "radius": 4, "outline": "none"}
    assert library.legacy_settings(("appearance_source", "appearance_theme")) == {}
