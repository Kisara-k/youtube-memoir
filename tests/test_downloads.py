import json

import httpx
import pytest
from conftest import BASE, make_archive, vid, watch_cell
from test_catalog import CHANNEL, FakeYouTube
from test_thumbnails import FakeImages, jpeg

from youtube_memoir import apikey, downloads, rules
from youtube_memoir.apikey import read_env_value
from youtube_memoir.catalog import refresh as refresh_mod
from youtube_memoir.catalog.youtube import YouTubeClient
from youtube_memoir.history.importer import import_archive
from youtube_memoir.jobs import JobBusy, Jobs
from youtube_memoir.media import images
from youtube_memoir.media.images import Fetcher
from youtube_memoir.progress import Progress

EVERY = {"op": "any", "items": [{"type": "everything"}]}


@pytest.fixture
def lib(library, tmp_path, monkeypatch):
    archive = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip",
                           watch=[watch_cell(vid(i), BASE + i * 100) for i in (1, 2, 3)]
                           + [watch_cell(vid(1), BASE + 900)])
    import_archive(library, archive)
    clock = {"t": 1_800_000_000}
    for mod in (refresh_mod, downloads, images):
        monkeypatch.setattr(mod, "now", lambda: clock["t"])
    library.clock = clock
    return library


def _client(fake):
    return YouTubeClient("test-key-123456", httpx.Client(transport=httpx.MockTransport(fake.handler)))


def test_selection_saved_validated_and_legacy_rules_read(lib):
    assert downloads.get_selection(lib, "details")["scope"] == "new"
    with lib.history.write() as conn:                       # rules saved before downloads existed
        conn.execute("INSERT INTO archive_rules VALUES('videos', ?, 0)", (json.dumps({"type": "pinned"}),))
    assert downloads.get_selection(lib, "images")["videos"] == {"type": "pinned"}
    saved = downloads.save_selection(lib, "images", {"videos": EVERY, "channels": {"type": "nothing"},
                                                     "scope": "stale", "days": 7})
    assert downloads.get_selection(lib, "images") == saved
    assert saved["workers"] == downloads.DEFAULT_WORKERS["images"]
    assert downloads.save_selection(lib, "images", {**saved, "workers": 3})["workers"] == 3
    for bad in ({**saved, "scope": "unavailable"}, {**saved, "days": -1}, {**saved, "videos": {"type": "x"}},
                {**saved, "workers": 0}, {**saved, "workers": 33}):
        with pytest.raises(rules.RuleError):
            downloads.save_selection(lib, "images", bad)


def test_details_phases_scope_and_channels_learned_from_videos(lib):
    fake = FakeYouTube()
    sel = downloads.defaults(lib)["details"]                 # every video, channels of those videos
    plan = downloads.plan(lib, "details", sel)
    assert plan["due"]["videos"] == 3 and plan["units"] >= 1 and plan["quota"]["left"] == 10_000
    progress = Progress()
    r = downloads.run_details(lib, sel, progress, lambda: False, client=_client(fake))
    assert r["videos"] == 3 and r["units"] == 2
    # The API names a channel Takeout did not: it is fetched in the same run.
    assert CHANNEL in [c for (c,) in lib.catalog.read().execute("SELECT channel_id FROM channel_current")]
    assert [p["key"] for p in progress.phases] == ["videos", "channels"]
    assert progress.phases[0]["done"] == 3 and progress.counts["fetched"] >= 4
    # "new" skips what is already fetched; "all" fetches everything again and reports changes.
    assert downloads.plan(lib, "details", sel)["due"] == {"videos": 0, "channels": 0}
    lib.clock["t"] += 60
    fake.titles[vid(2)] = "Second, renamed"
    r = downloads.run_details(lib, {**sel, "scope": "all"}, Progress(), lambda: False, client=_client(fake))
    assert r["videos"] == 3 and r["videos_changed"] == 1
    # "unavailable" picks only videos YouTube no longer shows.
    fake.omit.add(vid(3))
    downloads.run_details(lib, {**sel, "scope": "all"}, Progress(), lambda: False, client=_client(fake))
    assert downloads.plan(lib, "details", {**sel, "scope": "unavailable"})["due"]["videos"] == 1


def test_images_scope_cancel_and_resume(lib):
    fake = FakeImages()
    for i in (1, 2, 3):
        fake.files[f"/vi/{vid(i)}/mqdefault.jpg"] = (jpeg(320, 180, bytes([i])), f'"{i}"')
    fetcher = Fetcher(httpx.Client(transport=httpx.MockTransport(fake.handler)), delay=0, sleep=lambda s: None)
    sel = {"videos": EVERY, "channels": {"type": "nothing"}, "scope": "new", "days": 30}
    assert downloads.plan(lib, "images", sel)["new"]["videos"] == 3
    calls = {"n": 0}

    def cancel_after_first():
        calls["n"] += 1
        return calls["n"] > 1

    r = downloads.run_images(lib, sel, Progress(), cancel_after_first, fetcher=fetcher)
    assert r["stopped"] == "cancelled" and r["videos"] == 1 and r["requests"] > 0
    progress = Progress()
    r = downloads.run_images(lib, sel, progress, lambda: False, fetcher=fetcher)
    assert r["videos"] == 2                                   # continues with what is left
    assert progress.phases[0]["total"] == progress.phases[0]["done"] == 2 and progress.counts["new"] >= 2
    assert downloads.plan(lib, "images", sel)["due"]["videos"] == 0
    lib.clock["t"] += 8 * 86400
    assert downloads.plan(lib, "images", {**sel, "scope": "stale", "days": 7})["due"]["videos"] == 3
    assert downloads.plan(lib, "images", {**sel, "scope": "stale", "days": 30})["due"]["videos"] == 0


def test_one_download_of_a_kind_at_a_time(lib):
    jobs = Jobs(lib)
    jobs._queue.put = lambda _id: None                      # keep it queued
    sel = downloads.defaults(lib)["images"]
    first = jobs.submit("images", {"selection": sel})
    with pytest.raises(JobBusy):
        jobs.submit("images", {"selection": sel})
    jobs.cancel(first)
    assert jobs.list()[0]["state"] == "cancelled"
    jobs.submit("images", {"selection": sel})               # allowed again
    del jobs._queue.put
    jobs.stop()


def test_key_from_env_file(isolated_key):
    f = isolated_key
    f.write_text('# comment\nOTHER=1\nexport YOUTUBE_DATA_API_V3_KEY = "abc def"\nPLAIN=xyz # note\n', encoding="utf-8")
    assert read_env_value(f, "PLAIN") == "xyz" and read_env_value(f, "MISSING") is None
    assert apikey.get_api_key() == "abc def" and apikey.key_source() == ".env file"
    apikey.set_api_key("new-key-123456")                     # replaces only the key's line
    text = f.read_text(encoding="utf-8")
    assert "OTHER=1" in text and "PLAIN=xyz # note" in text and "abc def" not in text
    assert apikey.get_api_key() == "new-key-123456"
    apikey.clear_api_key()
    assert apikey.get_api_key() is None and "OTHER=1" in f.read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        apikey.set_api_key('bad"key')
