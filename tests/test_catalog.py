import json

import httpx
import pytest
from conftest import BASE, make_archive, vid, watch_cell

from youtube_memoir.catalog import refresh as refresh_mod
from youtube_memoir.catalog.youtube import YouTubeClient
from youtube_memoir.history.importer import import_archive

CHANNEL = "UC" + "5" * 22


class FakeYouTube:
    def __init__(self):
        self.titles = {vid(1): "First", vid(2): "Second", vid(3): "Third"}
        self.views = {vid(1): "10", vid(2): "20", vid(3): "30"}
        self.omit: set[str] = set()
        self.oembed = 401
        self.calls = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        assert "key" not in request.url.params, "the API key must never be in the URL"
        if request.url.path.endswith("/videos"):
            assert request.headers["X-goog-api-key"] == "test-key-123456"
            ids = request.url.params["id"].split(",")
            items = [{"kind": "youtube#video", "etag": f"e{len(self.calls)}", "id": i,
                      "snippet": {"title": self.titles[i], "description": "d", "channelId": CHANNEL,
                                  "channelTitle": "Chan", "publishedAt": "2020-01-01T00:00:00Z",
                                  "categoryId": "10", "thumbnails": {"default": {"url": "u"}}},
                      "contentDetails": {"duration": "PT3M5S"},
                      "status": {"privacyStatus": "public"},
                      "statistics": {"viewCount": self.views[i]}}
                     for i in ids if i in self.titles and i not in self.omit]
            return httpx.Response(200, json={"items": items})
        if request.url.path.endswith("/channels"):
            ids = request.url.params["id"].split(",")
            return httpx.Response(200, json={"items": [
                {"id": c, "snippet": {"title": "Chan", "description": "", "customUrl": "@chan",
                                      "thumbnails": {"high": {"url": "https://yt3.example/a=s800"}}},
                 "statistics": {"subscriberCount": "1000"},
                 "brandingSettings": {"image": {"bannerExternalUrl": "https://yt3.example/b"}}}
                for c in ids]})
        if request.url.path == "/oembed":
            return httpx.Response(self.oembed)
        return httpx.Response(404)


@pytest.fixture
def setup(library, tmp_path, monkeypatch):
    archive = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip",
                           watch=[watch_cell(vid(i), BASE + i * 100) for i in (1, 2, 3)])
    import_archive(library, archive)
    fake = FakeYouTube()
    client = YouTubeClient("test-key-123456", httpx.Client(transport=httpx.MockTransport(fake.handler)))
    clock = {"t": 1_800_000_000}
    monkeypatch.setattr(refresh_mod, "now", lambda: clock["t"])
    return library, fake, client, clock


def _versions(library, grp, entity="video", eid=None):
    eid = eid or vid(1)
    return library.catalog.read().execute(
        "SELECT payload, first_seen, last_confirmed FROM versions WHERE entity_type = ? AND entity_id = ? "
        "AND grp = ? ORDER BY first_seen", (entity, eid, grp)).fetchall()


def test_unchanged_refresh_extends_and_change_appends(setup):
    library, fake, client, clock = setup
    r = refresh_mod.refresh(library, client)
    # The Takeout entries name one channel; the API reports another for these videos: both fetched.
    assert r["videos"] == 3 and r["channels"] == 2
    clock["t"] += 86400
    refresh_mod.refresh(library, client, older_than_days=0)
    titles = _versions(library, "title")
    assert len(titles) == 1 and titles[0]["last_confirmed"] == clock["t"]
    assert len(_versions(library, "stats")) == 1           # unchanged statistics: no new row
    clock["t"] += 86400
    fake.titles[vid(1)] = "First (remastered)"
    fake.views[vid(1)] = "11"
    refresh_mod.refresh(library, client, older_than_days=0)
    titles = _versions(library, "title")
    assert [json.loads(t["payload"])["title"] for t in titles] == ["First", "First (remastered)"]
    assert len(_versions(library, "stats")) == 2
    assert len(_versions(library, "description")) == 1      # untouched groups are not copied
    cur = library.catalog.read().execute("SELECT title, title_versions, duration_s, channel_title "
                                         "FROM video_current WHERE video_id = ?", (vid(1),)).fetchone()
    assert dict(cur) == {"title": "First (remastered)", "title_versions": 2, "duration_s": 185,
                         "channel_title": "Chan"}


def test_missing_video_marked_private_and_details_kept(setup):
    library, fake, client, clock = setup
    refresh_mod.refresh(library, client)
    clock["t"] += 10
    fake.omit.add(vid(3))
    refresh_mod.refresh(library, client, older_than_days=0)
    cur = library.catalog.read().execute("SELECT title, availability FROM video_current WHERE video_id = ?",
                                         (vid(3),)).fetchone()
    assert cur["availability"] == "private" and cur["title"] == "Third"
    fake.oembed = 400
    clock["t"] += 10
    refresh_mod.refresh(library, client, video_ids=[vid(3)], include_channels=False)
    avail = [json.loads(v["payload"]) for v in _versions(library, "availability", eid=vid(3))]
    assert [a["status"] for a in avail] == ["available", "private", "unavailable"]


def test_selection_by_age_and_quota_limit(setup):
    library, fake, client, clock = setup
    assert len(refresh_mod.due_ids(library, "video", 30)) == 3
    refresh_mod.refresh(library, client)
    assert refresh_mod.due_ids(library, "video", 30) == []
    assert len(refresh_mod.due_ids(library, "video", 0)) == 3
    library.update_settings({"daily_quota": refresh_mod.quota_used(library)})
    r = refresh_mod.refresh(library, client, older_than_days=0)
    assert r["stopped"] and "quota" in r["stopped"].lower()


def test_channel_images_and_name(setup):
    library, fake, client, clock = setup
    refresh_mod.refresh(library, client)
    ch = library.catalog.read().execute("SELECT * FROM channel_current WHERE channel_id = ?", (CHANNEL,)).fetchone()
    assert ch["title"] == "Chan" and ch["handle"] == "@chan" and ch["banner_url"] == "https://yt3.example/b"
