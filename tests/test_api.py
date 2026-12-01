import pytest
from conftest import BASE, make_archive, search_cell, vid, watch_cell
from fastapi.testclient import TestClient

from youtube_memoir import apikey
from youtube_memoir.web.app import create_app

H = {"X-Memoir": "1"}


@pytest.fixture
def client(library):
    app = create_app(library, allowed_hosts=["testserver", "127.0.0.1"])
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
    cli.main(["--library", str(tmp_path / "lib"), "serve"])
    assert seen["host"] == "127.0.0.1" and seen["workers"] == 1


def test_nothing_downloads_on_its_own(client, library, tmp_path, monkeypatch):
    """Starting the app or importing never starts a details or images download."""
    monkeypatch.setenv(apikey.ENV_VAR, "test-key-123456")
    z = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", watch=[watch_cell(vid(1), BASE, "One")])
    with open(z, "rb") as fh:
        staged = client.post("/api/import/upload", files={"files": (z.name, fh, "application/zip")}, headers=H).json()
    client.post("/api/import", json={"items": [{"id": staged[0]["id"]}]}, headers=H)
    client.app.state.jobs.wait_idle()
    assert {j["kind"] for j in client.get("/api/jobs").json()} == {"import"}


def test_download_endpoints(client, library, tmp_path):
    import_z = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip",
                            watch=[watch_cell(vid(1), BASE, "One"), watch_cell(vid(1), BASE + 9, "One")])
    from youtube_memoir.history.importer import import_archive
    import_archive(library, import_z)
    got = client.get("/api/downloads/images").json()
    assert got["selection"]["scope"] == "new" and got["defaults"]["videos"]["op"] == "any"
    sel = {**got["selection"], "videos": {"type": "everything"}, "channels": {"type": "nothing"}}
    plan = client.post("/api/downloads/images/plan", json=sel, headers=H).json()
    assert plan["selected"] == {"videos": 1, "channels": 0} and plan["due"]["videos"] == 1
    assert client.post("/api/downloads/images/plan", json={**sel, "scope": "sometimes"}, headers=H).status_code == 400
    assert client.put("/api/downloads/details", json={**sel, "scope": "unavailable"}, headers=H).status_code == 200
    assert client.get("/api/downloads/details").json()["selection"]["scope"] == "unavailable"
    r = client.post("/api/downloads/details/start", json={"selection": sel}, headers=H)
    assert r.status_code == 400 and "API key" in r.json()["detail"]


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
    # Every count carries its split by account, for the bars beside it.
    account = str(client.get("/api/accounts").json()[0]["id"])
    assert client.get("/api/searches").json()["rows"][0]["per_account"] == {account: 2}
    assert client.get("/api/searches?sort=accounts").status_code == 200
    channels = client.get("/api/channels?sort=accounts").json()["rows"]
    assert all(sum(c["per_account"].values()) == c["watches"] for c in channels)
    heat = client.get("/api/heatmap").json()
    assert sum(c["count"] for c in heat) == 3
    acc = client.get("/api/accounts").json()
    assert acc[0]["label"] == "Main"
    assert client.get("/api/videos/doesnotexist").status_code == 404


def test_music_is_a_property_of_the_video(client, library, tmp_path):
    """One view on YouTube Music makes every watch of that video count as music in displays."""
    from youtube_memoir.history.importer import import_archive
    z = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip",
                     watch=[watch_cell(vid(1), BASE, "Song"), watch_cell(vid(1), BASE + 900, "Song", music=True),
                            watch_cell(vid(1), BASE + 1800, "Song"), watch_cell(vid(2), BASE + 2700, "Talk")])
    import_archive(library, z)
    music = client.get("/api/videos?platform=music").json()
    assert music["total"] == 1 and music["rows"][0]["watches"] == 3 and music["rows"][0]["music"]
    youtube = client.get("/api/videos?platform=youtube").json()
    assert [r["video_id"] for r in youtube["rows"]] == [vid(2)] and not youtube["rows"][0]["music"]
    assert client.get("/api/overview").json()["totals"]["music_watches"] == 3
    assert sum(p["count"] for p in client.get("/api/timeline?platform=music&kind=watch&granularity=year").json()) == 3
    # Stored events keep their own platform.
    detail = client.get(f"/api/videos/{vid(1)}").json()
    assert [w["platform"] for w in detail["watches"]] == ["youtube", "music", "youtube"]


def test_video_table_sorts_by_every_column(client, library, tmp_path):
    from youtube_memoir.history.importer import import_archive
    import_archive(library, make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", watch=[
        watch_cell(vid(1), BASE, "banana"), watch_cell(vid(1), BASE + 5000, "banana"),
        watch_cell(vid(2), BASE + 1000, "Apple"), watch_cell(vid(3), BASE + 2000, "cherry")]))
    import_archive(library, make_archive(tmp_path, "you takeout-20250401T100000Z-1-001.zip", watch=[
        watch_cell(vid(3), BASE + 3000, "cherry")]))

    def ids(sort, desc):
        rows = client.get(f"/api/videos?sort={sort}&desc={str(desc).lower()}").json()["rows"]
        return [r["video_id"] for r in rows]
    assert ids("video", False) == [vid(2), vid(1), vid(3)]          # Apple, banana, cherry (case ignored)
    assert ids("video", True) == [vid(3), vid(1), vid(2)]
    assert ids("first", False) == [vid(1), vid(2), vid(3)]
    assert ids("last", True) == [vid(1), vid(3), vid(2)]
    assert ids("accounts", True)[0] == vid(3)
    assert ids("watches", True)[2] == vid(2)
    assert "title_key" not in client.get("/api/videos?sort=video").json()["rows"][0]


def test_empty_account_selection_matches_nothing(client, library, tmp_path):
    from youtube_memoir.history.importer import import_archive
    import_archive(library, make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip",
                                         watch=[watch_cell(vid(1), BASE, "One")]))
    assert client.get("/api/overview?accounts=none").json()["totals"]["watches"] == 0
    assert client.get("/api/videos?accounts=none").json()["total"] == 0
    assert client.get("/api/videos").json()["total"] == 1
    assert client.get("/api/videos?accounts=x").status_code == 400


def test_account_display_settings(client):
    got = client.get("/api/settings").json()
    assert got["account_order"] == [] and got["account_colors"] == {}
    r = client.patch("/api/settings", json={"account_order": [2, 1], "account_colors": {"1": 3}}, headers=H)
    assert r.json()["account_order"] == [2, 1] and r.json()["account_colors"] == {"1": 3}
    mixed = {"1": 3, "2": "#33AAff"}
    assert client.patch("/api/settings", json={"account_colors": mixed}, headers=H).status_code == 200
    for invalid in (9, True, None, "#123", "#zzzzzz", "#12abcd\n", "red", "var(--accent)"):
        assert client.patch("/api/settings", json={"account_colors": {"1": invalid}}, headers=H).status_code == 400
    assert client.patch("/api/settings", json={"account_colors": None}, headers=H).status_code == 400
    assert client.get("/api/settings").json()["account_colors"] == mixed
    assert client.patch("/api/settings", json={"account_order": ["a"]}, headers=H).status_code == 400
