import struct

import httpx

from youtube_memoir.media import images
from youtube_memoir.media.images import Fetcher, archive_video


def jpeg(w: int, h: int, salt: bytes = b"") -> bytes:
    return b"\xff\xd8\xff\xc0\x00\x11\x08" + struct.pack(">HH", h, w) + b"\x03" + salt + b"\x00" * 20


class FakeImages:
    def __init__(self):
        self.files: dict[str, tuple[bytes, str]] = {}
        self.requests: list[str] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.requests.append(path)
        if path not in self.files:
            return httpx.Response(404, content=b"placeholder")
        data, etag = self.files[path]
        if request.headers.get("If-None-Match") == etag:
            return httpx.Response(304)
        return httpx.Response(200, content=data, headers={"ETag": etag})


def _fetcher(fake):
    return Fetcher(httpx.Client(transport=httpx.MockTransport(fake.handler)), delay=0, sleep=lambda s: None)


def test_chain_revalidation_new_version_and_gone(library):
    v = "abcdefghijk"
    fake = FakeImages()
    # 1280x720 exists only as JPEG; frames at the expected sizes.
    fake.files[f"/vi/{v}/maxresdefault.jpg"] = (jpeg(1280, 720, b"a"), '"100"')
    fake.files[f"/vi_webp/{v}/maxres1.webp"] = (b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 20, '"200"')
    fake.files[f"/vi/{v}/mq2.jpg"] = (jpeg(320, 180, b"b"), '"200"')
    fake.files[f"/vi/{v}/mq3.jpg"] = (jpeg(320, 180, b"c"), '"200"')
    out = archive_video(library, _fetcher(fake), v)
    assert out == {"new": 4, "same": 0, "gone": 0, "missing": 0}
    hist = {r["slot"]: r for r in images.image_history(library, "video", v)}
    assert hist["main"]["variant"] == "maxresdefault" and hist["main"]["format"] == "jpg"
    assert (hist["main"]["width"], hist["main"]["height"]) == (1280, 720)

    # Unchanged: conditional requests answer 304; frames 2-3 are confirmed through frame 1's group.
    fake.requests.clear()
    out = archive_video(library, _fetcher(fake), v)
    assert out["same"] == 4 and out["new"] == 0
    assert len(fake.requests) == 2

    # Main thumbnail changed: a new version is added, the old one kept.
    fake.files[f"/vi/{v}/maxresdefault.jpg"] = (jpeg(1280, 720, b"z"), '"300"')
    out = archive_video(library, _fetcher(fake), v)
    assert out["new"] == 1
    mains = [r for r in images.image_history(library, "video", v) if r["slot"] == "main"]
    assert len(mains) == 2

    # Video removed: everything 404s; the slots are marked gone, versions stay.
    fake.files.clear()
    out = archive_video(library, _fetcher(fake), v)
    assert out["gone"] == 4
    assert len(images.image_history(library, "video", v)) == 5
    states = {r["state"] for r in images.image_history(library, "video", v)}
    assert states == {"gone"}


def test_placeholder_404_is_never_stored(library):
    fake = FakeImages()
    out = archive_video(library, _fetcher(fake), "zzzzzzzzzzz")
    assert out["missing"] == 4
    assert library.thumbnails.read().execute("SELECT count(*) FROM blobs").fetchone()[0] == 0


def test_webp_preferred(library):
    v = "webpwebpweb"
    fake = FakeImages()
    fake.files[f"/vi_webp/{v}/maxresdefault.webp"] = (b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x01" * 20, '"1"')
    fake.files[f"/vi/{v}/maxresdefault.jpg"] = (jpeg(1280, 720), '"1"')
    archive_video(library, _fetcher(fake), v)
    main = [r for r in images.image_history(library, "video", v) if r["slot"] == "main"][0]
    assert main["format"] == "webp"


def test_banner_requested_at_full_size():
    assert images.full_size("https://yt3.googleusercontent.com/abc") == "https://yt3.googleusercontent.com/abc=s0"
    assert images.full_size("https://yt3.ggpht.com/abc=s800-c-k") == "https://yt3.ggpht.com/abc=s800-c-k"
