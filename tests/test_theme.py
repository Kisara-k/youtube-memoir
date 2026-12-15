"""Appearance endpoints over theme-kit 3: own settings, presets, apply and sync."""

import pytest
from fastapi.testclient import TestClient

from youtube_memoir.web.app import create_app

H = {"X-Memoir": "1"}


@pytest.fixture
def client(library):
    app = create_app(library, allowed_hosts=["testserver", "127.0.0.1"])
    with TestClient(app) as c:
        yield c


def test_first_run_is_glass_green_applied_to_the_apps_own_settings(client, isolated_theme):
    body = client.get("/api/theme").json()
    assert body["preset"] == "glass-green" and not body["synced"] and not body["modified"]
    assert body["settings"] == {"mode": "system", "contrast": "standard", "accent": "#5fe0a8", "surface": "#2f6f5a",
                                "material": "glass", "radius": 8, "outline": "subtle"}
    assert {p["id"] for p in body["presets"]} >= {"glass-green", "tempo", "graphite"}
    assert all(p["built_in"] for p in body["presets"]) and body["warnings"] == []
    assert body["paths"] == {"settings": str(isolated_theme / "app" / "appearance.toml"),
                             "presets": str(isolated_theme / "presets")}


def test_stylesheet_has_etag_and_revalidates(client):
    first = client.get("/api/theme.css")
    assert first.headers["content-type"].startswith("text/css") and "--t-accent:" in first.text
    assert first.headers["cache-control"] == "no-cache"
    etag = first.headers["etag"]
    assert client.get("/api/theme.css", headers={"If-None-Match": etag}).status_code == 304
    client.put("/api/theme", headers=H, json={"settings": {"mode": "dark"}})
    assert client.get("/api/theme.css").headers["etag"] != etag


def test_settings_are_saved_in_the_apps_file_and_keep_hand_edits(client, isolated_theme):
    own = isolated_theme / "app" / "appearance.toml"
    client.put("/api/theme", headers=H, json={"settings": {"mode": "dark"}})
    own.write_text(own.read_text() + "# my note\n", encoding="utf-8")
    body = client.put("/api/theme", headers=H, json={"settings": {"material": "solid", "radius": 12}}).json()
    assert body["settings"]["material"] == "solid" and body["settings"]["radius"] == 12 and body["modified"]
    text = own.read_text()
    assert "# my note" in text and 'material = "solid"' in text and 'mode = "dark"' in text
    assert list((isolated_theme / "presets").glob("*.toml")) == []  # nothing outside the app changed


def test_apply_then_sync_then_no_preset(client, isolated_theme):
    body = client.post("/api/theme/preset", headers=H, json={"preset": "tempo"}).json()
    assert body["preset"] == "tempo" and not body["synced"] and body["settings"]["accent"] == "#f5a25b"
    body = client.put("/api/theme", headers=H, json={"settings": {"radius": 3}}).json()
    assert body["modified"] and not (isolated_theme / "presets" / "tempo.toml").exists()  # applied, not synced
    body = client.post("/api/theme/sync", headers=H, json={"on": True}).json()
    assert body["synced"] and body["settings"]["radius"] == 10  # starting sync takes the preset's values
    body = client.put("/api/theme", headers=H, json={"settings": {"radius": 5, "mode": "dark"}}).json()
    preset = (isolated_theme / "presets" / "tempo.toml").read_text()
    assert "radius = 5" in preset and "mode" not in preset  # the preset has no mode, so that stays the app's
    assert body["settings"]["mode"] == "dark" and not body["modified"]
    body = client.post("/api/theme/preset", headers=H, json={"preset": None}).json()
    assert body["preset"] is None and not body["synced"] and body["settings"]["radius"] == 5
    assert client.post("/api/theme/sync", headers=H, json={"on": True}).status_code == 400  # nothing to sync with


def test_save_rename_and_delete_a_preset(client, isolated_theme):
    client.put("/api/theme", headers=H, json={"settings": {"accent": "#f59a5b"}})
    body = client.post("/api/theme/presets", headers=H, json={"name": "Sunset"}).json()
    assert body["preset"] == "sunset" and not body["modified"] and (isolated_theme / "presets" / "sunset.toml").exists()
    body = client.patch("/api/theme/presets/sunset", headers=H, json={"name": "Dusk"}).json()
    assert {"id": "sunset", "name": "Dusk", "built_in": False, "accent": "#f59a5b", "surface": "#2f6f5a"} in body["presets"]
    assert client.patch("/api/theme/presets/tempo", headers=H, json={"name": "X"}).status_code == 409  # built in
    assert client.delete("/api/theme/presets/tempo", headers=H).status_code == 409
    body = client.delete("/api/theme/presets/sunset", headers=H).json()
    assert body["preset"] is None and body["settings"]["accent"] == "#f59a5b"  # the look stays


V2_SHARED = """schema = 1
theme = "graphite"
mode = "dark"
contrast = "more"
palette = ["#aa0000"]

[overrides.graphite]
radius = 4
outline = "none"
"""


def test_a_theme_kit_2_setup_becomes_own_settings_and_presets(library, isolated_theme):
    shared, own = isolated_theme / "shared", isolated_theme / "app" / "appearance.toml"
    (shared / "themes").mkdir(parents=True)
    (shared / "appearance.toml").write_text(V2_SHARED, encoding="utf-8")
    (shared / "themes" / "mine.toml").write_text('schema = 1\nname = "Mine"\n[seeds]\naccent = "#aa0000"\nsurface = "#333333"\n')
    own.parent.mkdir(parents=True)
    own.write_text('schema = 1\nfollow = "shared"\n', encoding="utf-8")
    with TestClient(create_app(library, allowed_hosts=["testserver"])) as c:
        body = c.get("/api/theme").json()
    assert body["preset"] == "graphite" and not body["synced"] and body["modified"] and body["warnings"] == []
    assert body["settings"] == {"mode": "dark", "contrast": "more", "accent": "#5b9cf5", "surface": "#5f6368",
                                "material": "solid", "radius": 4, "outline": "none"}
    assert body["palette"] == ["#aa0000"] and "mine" in {p["id"] for p in body["presets"]}
    assert (shared / "appearance.toml").read_text() == V2_SHARED and "follow" not in own.read_text()


def test_invalid_input_is_rejected(client):
    assert client.put("/api/theme", headers=H, json={"settings": {"mode": "dim"}}).status_code == 422
    assert client.put("/api/theme", headers=H, json={"settings": {"accent": "red"}}).status_code == 422
    assert client.put("/api/theme", headers=H, json={"palette_add": ["red"]}).status_code == 400
    assert client.post("/api/theme/preset", headers=H, json={"preset": "Bad Id"}).status_code == 422
    assert client.post("/api/theme/preset", headers=H, json={"preset": "missing"}).status_code == 400
    assert client.put("/api/theme", json={"settings": {"mode": "dark"}}).status_code == 403  # X-Memoir required


def test_unparsable_file_is_refused_with_409(client, isolated_theme):
    own = isolated_theme / "app" / "appearance.toml"
    own.parent.mkdir(parents=True, exist_ok=True)
    own.write_text('schema = 2\n[settings]\nmode = "da', encoding="utf-8")
    assert any("not valid TOML" in w for w in client.get("/api/theme").json()["warnings"])
    assert client.put("/api/theme", headers=H, json={"settings": {"mode": "dark"}}).status_code == 409
    assert own.read_text() == 'schema = 2\n[settings]\nmode = "da'


def test_palette_add_and_remove(client):
    client.put("/api/theme", headers=H, json={"palette_add": ["#AA0000", "#00aa00"]})
    body = client.put("/api/theme", headers=H, json={"palette_remove": ["#aa0000"]}).json()
    assert body["palette"] == ["#00aa00"]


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
    body = client.put("/api/theme", headers=H, json={"reset_controls": True}).json()
    assert body["controls"]["customized"] is False and not (isolated_theme / "app" / "controls.toml").exists()


def test_more_contrast_keeps_the_field_border(client):
    client.put("/api/theme", headers=H, json={"settings": {"contrast": "more"}, "controls": {"field_border": 0}})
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
