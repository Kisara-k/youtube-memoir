"""Appearance endpoints over theme-kit 2 (Libraries/theme-kit DESIGN, youtube-memoir integration)."""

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


def test_defaults_are_the_apps_own_glass_green(client, isolated_theme):
    body = client.get("/api/theme").json()
    assert "follow" not in body and body["theme"] == "glass-green" and body["mode"] == "system"
    assert {t["id"] for t in body["themes"]} >= {"glass-green", "tempo", "graphite"}
    assert body["warnings"] == [] and body["paths"]["active"] == str(isolated_theme / "app" / "appearance.toml")
    assert set(body["paths"]) == {"active", "themes"}
    assert not (isolated_theme / "shared" / "appearance.toml").exists()


def test_stylesheet_has_etag_and_revalidates(client):
    first = client.get("/api/theme.css")
    assert first.headers["content-type"].startswith("text/css") and "--t-accent:" in first.text
    assert first.headers["cache-control"] == "no-cache"
    etag = first.headers["etag"]
    assert client.get("/api/theme.css", headers={"If-None-Match": etag}).status_code == 304
    client.put("/api/theme", headers=H, json={"mode": "dark"})
    assert client.get("/api/theme.css").headers["etag"] != etag


def test_patch_writes_only_overrides_and_keeps_hand_edits(client, isolated_theme):
    own = isolated_theme / "app" / "appearance.toml"
    client.put("/api/theme", headers=H, json={"mode": "dark"})
    own.write_text(own.read_text() + "# my note\n", encoding="utf-8")
    body = client.put("/api/theme", headers=H, json={"overrides": {"glass-green": {"accent": "#f59a5b", "radius": 12}}}).json()
    assert body["effective"]["accent"] == "#f59a5b" and body["effective"]["radius"] == 12
    text = own.read_text()
    assert "# my note" in text and "[overrides.glass-green]" in text and 'mode = "dark"' in text


SHARED = """schema = 1
theme = "graphite"
mode = "dark"
contrast = "more"
palette = ["#aa0000"]

[overrides.graphite]
radius = 4
outline = "none"
"""


@pytest.mark.parametrize("own_before", [None, 'schema = 1\nfollow = "shared"\n\n[overrides.graphite]\naccent = "#123456"\n'])
def test_shared_appearance_is_copied_into_the_apps_file_once(library, isolated_theme, own_before):
    shared, own = isolated_theme / "shared" / "appearance.toml", isolated_theme / "app" / "appearance.toml"
    shared.parent.mkdir(parents=True)
    shared.write_text(SHARED, encoding="utf-8")
    if own_before:
        own.parent.mkdir(parents=True)
        own.write_text(own_before, encoding="utf-8")
    with TestClient(create_app(library, allowed_hosts=["testserver"])) as c:
        body = c.get("/api/theme").json()
        assert (body["theme"], body["mode"], body["contrast"], body["palette"]) == ("graphite", "dark", "more", ["#aa0000"])
        assert body["overrides"] == {"radius": 4, "outline": "none"}  # and not the stale accent
        assert body["paths"]["active"] == str(own) and 'follow = "app"' in own.read_text()
        c.put("/api/theme", headers=H, json={"mode": "light"})
    assert shared.read_text() == SHARED
    shared.write_text(SHARED.replace("graphite", "tempo"), encoding="utf-8")  # later changes there do not reach the app
    with TestClient(create_app(library, allowed_hosts=["testserver"])) as c:
        body = c.get("/api/theme").json()
    assert body["theme"] == "graphite" and body["mode"] == "light"


def test_put_ignores_follow(client, isolated_theme):
    body = client.put("/api/theme", headers=H, json={"follow": "shared", "theme": "graphite"}).json()
    assert body["theme"] == "graphite" and body["paths"]["active"] == str(isolated_theme / "app" / "appearance.toml")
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
    own = isolated_theme / "app" / "appearance.toml"
    own.parent.mkdir(parents=True, exist_ok=True)
    own.write_text('schema = 1\nmode = "da', encoding="utf-8")
    assert any("not valid TOML" in w for w in client.get("/api/theme").json()["warnings"])
    assert client.put("/api/theme", headers=H, json={"mode": "dark"}).status_code == 409
    assert own.read_text() == 'schema = 1\nmode = "da'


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
    assert body["mode"] == "light"
    assert body["effective"] == {"accent": "#123456", "surface": "#2f6f5a", "material": "glass", "radius": 4, "outline": "none"}
    assert library.legacy_settings(("appearance_source", "appearance_theme")) == {}


def test_control_shape_defaults_patch_and_css(client, isolated_theme):
    body = client.get("/api/theme").json()
    assert body["controls"] == {"corners": None, "panel_border": None, "field_border": 100, "button_border": 0,
                                "defaults": {"corners": 5, "panel_border": 22}, "customized": False}
    css = client.get("/api/theme.css")
    assert "--t-control-radius: calc(var(--t-radius) * 0.625);" in css.text
    assert "--t-field-border-color: var(--t-control-border);" in css.text
    assert "--t-button-border-color: transparent;" in css.text and "--t-outline" not in css.text.split("Corners and borders")[1]
    body = client.put("/api/theme", headers=H, json={"controls": {"corners": 15, "field_border": 30, "panel_border": 0}}).json()
    assert body["controls"]["corners"] == 15 and body["controls"]["customized"] is True
    assert body["version"] != css.headers["etag"].strip('"')
    after = client.get("/api/theme.css")
    assert after.headers["etag"] == f'"{body["version"]}"'
    assert "--t-control-radius: 15px;" in after.text and "--t-outline: transparent;" in after.text
    assert "--t-field-border-color: color-mix(in srgb, var(--t-control-border) 30%, transparent);" in after.text
    # The system's more-contrast request restores the full field border.
    assert "@media (prefers-contrast: more), (forced-colors: active)" in after.text
    assert "corners = 15" in (isolated_theme / "app" / "controls.toml").read_text()
    assert not (isolated_theme / "shared" / "appearance.toml").exists()  # corners and borders are this app's own
    body = client.put("/api/theme", headers=H, json={"reset_controls": True}).json()
    assert body["controls"]["customized"] is False and not (isolated_theme / "app" / "controls.toml").exists()


def test_more_contrast_keeps_the_field_border(client):
    client.put("/api/theme", headers=H, json={"contrast": "more", "controls": {"field_border": 0}})
    assert "--t-field-border-color: var(--t-control-border);" in client.get("/api/theme.css").text


def test_control_shape_rejects_and_tolerates_bad_values(client, isolated_theme):
    assert client.put("/api/theme", headers=H, json={"controls": {"corners": 40}}).status_code == 422
    path = isolated_theme / "app" / "controls.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    # Named steps from the first version of the file still load; bad values fall back with a warning.
    path.write_text('corners = "match"\nfield_border = "subtle"\nbutton_border = 250\nglow = 1\n', encoding="utf-8")
    body = client.get("/api/theme").json()
    assert (body["controls"]["corners"], body["controls"]["field_border"], body["controls"]["button_border"]) == (None, 45, 0)
    assert sum("controls.toml" in w for w in body["warnings"]) == 2
