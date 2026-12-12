import json

import pytest
from fastapi.testclient import TestClient

from youtube_memoir.web import theme_kit
from youtube_memoir.web.app import create_app

H = {"X-Memoir": "1"}


@pytest.fixture
def client(library):
    app = create_app(library, allowed_hosts=["testserver", "127.0.0.1"])
    with TestClient(app) as c:
        yield c


def test_defaults_to_local_kit_default(client, isolated_theme):
    body = client.get("/api/theme").json()
    assert body["source"] == "local" and body["local"] is None and body["shared"] is None
    assert body["theme"] == theme_kit.DEFAULT_THEME
    assert body["shared_path"] == str(isolated_theme)


def test_local_theme_is_validated_and_kept_in_the_library(client, isolated_theme):
    put = client.put("/api/theme", headers=H, json={"source": "local", "theme": {
        "mode": "light", "accent": "#AABBCC", "radius": 99, "border": "loud", "extra": 1}})
    theme = put.json()["theme"]
    assert theme["mode"] == "light" and theme["accent"] == "#aabbcc" and theme["radius"] == 20
    assert theme["border"] == "subtle" and "extra" not in theme
    assert not isolated_theme.exists()
    assert client.get("/api/settings").json()["appearance_theme"]["accent"] == "#aabbcc"


def test_shared_theme_round_trip_and_external_change(client, isolated_theme):
    client.put("/api/theme", headers=H, json={"source": "local", "theme": {"accent": "#111111"}})
    body = client.put("/api/theme", headers=H, json={"source": "shared", "theme": {"accent": "#222222"}}).json()
    assert body["source"] == "shared" and body["theme"]["accent"] == "#222222"
    assert body["local"]["accent"] == "#111111"
    assert json.loads(isolated_theme.read_text(encoding="utf-8"))["accent"] == "#222222"
    # Another app writes the shared file: the next read follows it.
    isolated_theme.write_text(json.dumps({"schemaVersion": 1, "accent": "#333333", "material": "solid"}), encoding="utf-8")
    theme = client.get("/api/theme").json()["theme"]
    assert theme["accent"] == "#333333" and theme["material"] == "solid" and theme["mode"] == "system"
    # Switching back to local restores this app's own theme and leaves the shared file alone.
    back = client.put("/api/theme", headers=H, json={"source": "local", "theme": body["local"]}).json()
    assert back["theme"]["accent"] == "#111111" and back["shared"]["accent"] == "#333333"


def test_damaged_shared_file_falls_back(client, isolated_theme):
    client.put("/api/theme", headers=H, json={"source": "shared", "theme": {}})
    isolated_theme.write_text("{not json", encoding="utf-8")
    body = client.get("/api/theme").json()
    assert body["shared"] is None and body["theme"] == theme_kit.DEFAULT_THEME


def test_theme_change_requires_header(client):
    assert client.put("/api/theme", json={"source": "local", "theme": {}}).status_code == 403
