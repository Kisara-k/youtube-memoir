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


LINKED = {"field_corners": None, "button_corners": None, "panel_border": None, "field_border": None, "button_border": None,
          "animations": "system", "transparency": "system"}


def test_corners_and_borders_are_linked_by_default(client, isolated_theme):
    body = client.get("/api/theme").json()
    assert body["controls"] == {**LINKED, "customized": False, "effective": {
        "field_corners": 8, "button_corners": 8, "panel_border": 22, "field_border": 22, "button_border": 22}}
    css = client.get("/api/theme.css").text.split("Corners and borders")[1]
    assert "--t-field-radius: var(--t-radius);" in css and "--t-button-radius: var(--t-field-radius);" in css
    assert "--t-field-border-color: var(--t-outline);" in css
    assert "--t-button-border-color: var(--t-field-border-color);" in css and "--t-outline:" not in css
    # Linked values follow the panels.
    body = client.put("/api/theme", headers=H, json={"settings": {"radius": 12, "outline": "strong"}}).json()
    assert body["controls"]["effective"] == {"field_corners": 12, "button_corners": 12, "panel_border": 40,
                                             "field_border": 40, "button_border": 40}


def test_unlinking_and_linking_corners_and_borders(client, isolated_theme):
    first = client.get("/api/theme.css")
    change = {"field_corners": 3, "field_border": 30, "panel_border": 0}
    body = client.put("/api/theme", headers=H, json={"controls": change}).json()
    assert body["controls"]["customized"] is True and body["controls"]["button_corners"] is None
    assert body["controls"]["effective"] == {"field_corners": 3, "button_corners": 3, "panel_border": 0,
                                             "field_border": 30, "button_border": 30}  # buttons still follow fields
    assert body["version"] != first.headers["etag"].strip('"')
    after = client.get("/api/theme.css")
    assert after.headers["etag"] == f'"{body["version"]}"'
    assert "--t-field-radius: 3px;" in after.text and "--t-outline: transparent;" in after.text
    assert "--t-field-border-color: color-mix(in srgb, var(--t-control-border) 30%, transparent);" in after.text
    # The system's more-contrast request restores the full field border.
    assert "@media (prefers-contrast: more), (forced-colors: active)" in after.text
    text = (isolated_theme / "app" / "controls.toml").read_text()
    assert "version = 2" in text and "field_corners = 3" in text and "button_corners" not in text
    body = client.put("/api/theme", headers=H, json={"controls": {"button_corners": 15, "field_corners": None}}).json()
    assert body["controls"]["effective"]["field_corners"] == 8 and body["controls"]["effective"]["button_corners"] == 15
    body = client.put("/api/theme", headers=H, json={"reset_controls": True}).json()
    assert body["controls"]["customized"] is False and not (isolated_theme / "app" / "controls.toml").exists()


def test_animations_follow_the_system_until_set_and_survive_reset(client, isolated_theme):
    assert "--t-motion" not in client.get("/api/theme.css").text
    for value, motion in (("on", 1), ("off", 0)):
        body = client.put("/api/theme", headers=H, json={"controls": {"animations": value}}).json()
        assert body["controls"]["animations"] == value and body["controls"]["customized"] is False
        assert f"--t-motion: {motion};" in client.get("/api/theme.css").text
    client.put("/api/theme", headers=H, json={"controls": {"field_corners": 3}})
    body = client.put("/api/theme", headers=H, json={"reset_controls": True}).json()
    assert body["controls"]["animations"] == "off" and body["controls"]["field_corners"] is None
    body = client.put("/api/theme", headers=H, json={"controls": {"animations": "system"}}).json()
    assert body["controls"]["animations"] == "system" and "--t-motion" not in client.get("/api/theme.css").text
    for bad in ("fast", None):
        assert client.put("/api/theme", headers=H, json={"controls": {"animations": bad}}).status_code == 422
    (isolated_theme / "app" / "controls.toml").write_text('version = 2\nanimations = ["on"]\n', encoding="utf-8")
    body = client.get("/api/theme").json()
    assert body["controls"]["animations"] == "system" and any("animations" in w for w in body["warnings"])


def test_transparency_follows_windows_until_set_and_survives_reset(client, isolated_theme, monkeypatch):
    def css():
        return client.get("/api/theme.css").text

    def put(value):
        return client.put("/api/theme", headers=H, json={"controls": {"transparency": value}})

    def blurred():
        return "--t-blur: blur" in css()

    assert blurred() and "prefers-reduced-transparency" in css()  # system, Windows on
    monkeypatch.setenv("AGENTIC_THEME_TRANSPARENCY", "0")
    assert not blurred()
    body = put("on").json()  # on wins over Windows, and over the browser passing Windows' setting on
    assert body["controls"]["transparency"] == "on" and body["controls"]["customized"] is False
    assert blurred() and "prefers-reduced-transparency" not in css()
    assert "(prefers-contrast: more)" in css() and "(forced-colors: active)" in css()
    client.post("/api/theme/preset", headers=H, json={"preset": "graphite"})  # its solid material does not count here
    assert blurred()
    monkeypatch.setenv("AGENTIC_THEME_TRANSPARENCY", "1")
    put("off")
    assert not blurred()
    body = client.put("/api/theme", headers=H, json={"reset_controls": True}).json()
    assert body["controls"]["transparency"] == "off"
    put("system")
    assert blurred() and not (isolated_theme / "app" / "controls.toml").read_text().count("transparency =")
    assert put("maybe").status_code == 422


def test_more_contrast_keeps_the_field_border(client):
    client.put("/api/theme", headers=H, json={"settings": {"contrast": "more"}, "controls": {"field_border": 0}})
    assert "--t-field-border-color: var(--t-control-border);" in client.get("/api/theme.css").text


def test_control_settings_reject_bad_values_and_read_older_files(client, isolated_theme):
    assert client.put("/api/theme", headers=H, json={"controls": {"field_corners": 40}}).status_code == 422
    path = isolated_theme / "app" / "controls.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    # Before links: one corner value for fields and buttons, and both borders always written.
    path.write_text("corners = 3\nfield_border = 45\nbutton_border = 45\n", encoding="utf-8")
    shape = client.get("/api/theme").json()["controls"]
    assert (shape["field_corners"], shape["button_corners"], shape["field_border"], shape["button_border"]) == (3, None, 45, None)
    assert shape["effective"]["button_corners"] == 3 and shape["effective"]["button_border"] == 45  # the same look
    # Named steps from the first version still load; bad values fall back with a warning.
    path.write_text('corners = "match"\nfield_border = "subtle"\nbutton_border = 250\nglow = 1\n', encoding="utf-8")
    body = client.get("/api/theme").json()
    shape = body["controls"]
    assert (shape["field_corners"], shape["field_border"], shape["button_border"]) == (None, 45, None)
    assert sum("controls.toml" in w for w in body["warnings"]) == 2
