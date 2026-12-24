"""Appearance endpoints over theme-kit; the kit itself is tested in Libraries/theme-kit."""

import pytest
from fastapi.testclient import TestClient

from youtube_memoir.web.app import create_app

H = {"X-Memoir": "1"}


@pytest.fixture
def client(library):
    app = create_app(library, allowed_hosts=["testserver", "127.0.0.1"])
    with TestClient(app) as c:
        yield c


def call(client, op, **args):
    return client.post("/api/theme", headers=H, json={"op": op, "args": args})


def test_the_app_has_its_own_settings_and_the_shared_presets(client, isolated_theme):
    body = client.get("/api/theme").json()
    assert body["preset"] == "glass-green" and not body["modified"] and body["warnings"] == []
    assert body["paths"] == {"settings": str(isolated_theme / "app" / "appearance.toml"),
                             "presets": str(isolated_theme / "presets")}
    assert client.post("/api/theme", json={"op": "reset"}).status_code == 403  # changes need the app's header


def test_a_change_is_saved_and_changes_the_stylesheet(client, isolated_theme):
    first = client.get("/api/theme.css")
    etag = first.headers["etag"]
    assert first.headers["content-type"].startswith("text/css") and first.headers["cache-control"] == "no-cache"
    assert client.get("/api/theme.css", headers={"If-None-Match": etag}).status_code == 304
    body = call(client, "patch", settings={"mode": "dark", "field_corners": 3, "animations": "off"}).json()
    assert body["settings"]["field_corners"] == 3 and body["effective"]["button_corners"] == 3 and body["modified"]
    after = client.get("/api/theme.css")
    assert after.headers["etag"] == f'"{body["version"]}"' != etag
    assert "--t-field-radius: 3px;" in after.text and "--t-motion: 0;" in after.text
    assert "field_corners = 3" in (isolated_theme / "app" / "appearance.toml").read_text()


def test_problems_have_a_status_and_a_message(client):
    assert call(client, "patch", settings={"radius": 99}).status_code == 400
    assert call(client, "dance").status_code == 400
    refused = call(client, "rename_preset", preset="tempo", name="X")
    assert refused.status_code == 409 and "built in" in refused.json()["detail"]


def test_the_old_controls_file_is_taken_over_once(library, isolated_theme):
    app_dir = isolated_theme / "app"
    app_dir.mkdir(parents=True, exist_ok=True)
    (app_dir / "controls.toml").write_text('version = 2\npanel_border = 20\ntransparency = "on"\n')
    with TestClient(create_app(library, allowed_hosts=["testserver"])) as c:
        body = c.get("/api/theme").json()
    assert body["settings"]["panel_border"] == 20 and body["settings"]["transparency"] == "on"
    assert body["settings"]["field_border"] == "linked" and body["preset"] == "glass-green"
    assert not (app_dir / "controls.toml").exists() and (app_dir / "controls.v2.toml").exists()
