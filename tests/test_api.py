import pytest
from conftest import BASE, make_archive, search_cell, vid, watch_cell
from fastapi.testclient import TestClient

from youtube_memoir import apikey
from youtube_memoir.web.app import create_app

H = {"X-Memoir": "1"}


@pytest.fixture
def client(library):
    app = create_app(library, start_jobs=False, allowed_hosts=["testserver", "127.0.0.1"])
    with TestClient(app) as c:
        yield c


def test_mutation_requires_header_and_trusted_host(client, library):
    assert client.patch("/api/settings", json={"refresh_days": 7}).status_code == 403
    assert client.patch("/api/settings", json={"refresh_days": 7}, headers=H).json()["refresh_days"] == 7
    assert client.get("/api/status", headers={"Host": "evil.example"}).status_code == 400


def test_settings_never_return_key(client, monkeypatch):
    monkeypatch.setenv(apikey.ENV_VAR, "secret-value-123456")
    body = client.get("/api/settings").text
    assert "secret-value" not in body and '"api_key":"environment"' in body


def test_server_binds_loopback(monkeypatch, tmp_path):
    import uvicorn

    from youtube_memoir import cli
    seen = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: seen.update(kw))
    cli.main(["--library", str(tmp_path / "lib"), "serve", "--no-scheduler"])
    assert seen["host"] == "127.0.0.1" and seen["workers"] == 1


def test_upload_import_and_insights(client, library, tmp_path):
    z = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip",
                     watch=[watch_cell(vid(1), BASE, "One"), watch_cell(vid(1), BASE + 99, "One"),
                            watch_cell(vid(2), BASE + 500, "Two", music=True),
                            watch_cell(vid(9), BASE + 600, "Ad", ad=True)],
                     search=[search_cell("Cats", BASE + 10), search_cell("cats", BASE + 20)])
    with open(z, "rb") as fh:
        staged = client.post("/api/import/upload", files={"files": (z.name, fh, "application/zip")},
                             headers=H).json()
    assert staged[0]["suggested_label"] == "me" and staged[0]["has_history"]
    r = client.post("/api/import", json={"items": [{"id": staged[0]["id"], "label": "Main"}]}, headers=H)
    assert r.status_code == 200
    client.app.state.jobs.wait_idle()
    ov = client.get("/api/overview").json()
    assert ov["totals"]["watches"] == 3 and ov["totals"]["videos"] == 2
    assert ov["totals"]["searches"] == 2 and ov["totals"]["terms"] == 1
    assert ov["totals"]["music_watches"] == 1 and ov["totals"]["rewatched_videos"] == 1
    assert client.get("/api/overview?ads=true").json()["totals"]["watches"] == 4
    vids = client.get("/api/videos").json()
    assert vids["rows"][0]["video_id"] == vid(1) and vids["rows"][0]["watches"] == 2
    assert vids["rows"][0]["title"] == "One"
    assert client.get("/api/videos?platform=music").json()["total"] == 1
    detail = client.get(f"/api/videos/{vid(1)}").json()
    assert len(detail["watches"]) == 2 and detail["takeout_titles"][0]["title"] == "One"
    assert client.get("/api/searches").json()["rows"][0] == {
        **client.get("/api/searches").json()["rows"][0], "term": "cats", "count": 2}
    heat = client.get("/api/heatmap").json()
    assert sum(c["count"] for c in heat) == 3
    acc = client.get("/api/accounts").json()
    assert acc[0]["label"] == "Main"
    assert client.get("/api/videos/doesnotexist").status_code == 404
