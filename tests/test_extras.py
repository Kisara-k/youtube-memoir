"""Other Takeout lists: playlists, subscriptions, comments, live chats, clips, music, channel, uploads."""

import json
import zipfile

from conftest import BASE, make_archive, totals, vid, watch_cell

from youtube_memoir.history import lists as hl
from youtube_memoir.history.importer import import_archive, inspect_archive, read_pending_lists
from youtube_memoir.history.insights import Filters
from youtube_memoir.takeout.lists import parse, segments

ME = ("UC" + "m" * 22, "Me")
SUB_A, SUB_B = "UC" + "a" * 22, "UC" + "b" * 22


def iso(ts: int) -> str:
    from datetime import UTC, datetime
    return datetime.fromtimestamp(ts, UTC).isoformat()


def lists_files(playlists=(("PLone", "One Direction", [1, 2]), ("PLtwin", "one Direction", [3]),
                           ("PLwl", "Watch later", [4, 1])),
                subs=((SUB_A, "Alpha"), (SUB_B, "Beta")), comments=None, split_comments=True) -> dict:
    files = {}
    rows = ["Playlist ID,Add new videos to top,Playlist Title (Original),Playlist Title (Original) Language,"
            "Playlist Create Timestamp,Playlist Update Timestamp,Playlist Video Order,Playlist Visibility"]
    for i, (pid, title, videos) in enumerate(playlists):
        rows.append(f"{pid},True,{title},en,{iso(BASE + i)},{iso(BASE + 100 + i)},Manual,Private")
        name = f"{title}-videos.csv" if title != "one Direction" else "one Direction-videos(1).csv"
        files[f"playlists/{name}"] = "Video ID,Playlist Video Creation Timestamp\n" + "".join(
            f"{vid(n)},{iso(BASE + 1000 + n)}\n" for n in videos)
    files["playlists/playlists.csv"] = "\n".join(rows) + "\n"
    files["subscriptions/subscriptions.csv"] = "Channel Id,Channel Url,Channel Title\n" + "".join(
        f"{cid},http://www.youtube.com/channel/{cid},{name}\n" for cid, name in subs)
    head = ("Comment ID,Channel ID,Comment Create Timestamp,Price,Parent Comment ID,Video ID,Comment Text,"
            "Top-Level Comment ID\n")
    comments = comments if comments is not None else [
        ("c1", BASE + 10, vid(1), '{"text":"Nice "},{"text":"@x","mention":{"externalChannelId":"UCx"}}', ""),
        ("c2", BASE + 20, vid(5),
         '{"text":"at "},{"text":"1:02","videoLink":{"externalVideoId":"v","startTimeSeconds":62}}', "c0"),
        ("c3", BASE + 30, vid(5), '{"text":"plain, with comma"}', ""),
    ]

    def line(c):
        text = '"' + c[3].replace('"', '""') + '"'
        return f"{c[0]},{ME[0]},{iso(c[1])},0,{c[4]},{c[2]},{text},{c[4]}\n"
    if split_comments and len(comments) > 1:
        files["comments/comments.csv"] = head + "".join(line(c) for c in comments[:1])
        files["comments/comments(1).csv"] = head + "".join(line(c) for c in comments[1:])
    else:
        files["comments/comments.csv"] = head + "".join(line(c) for c in comments)
    files["live chats/live chats.csv"] = ("Live Chat ID,Channel ID,Live Chat Create Timestamp,Price,Video ID,"
                                          f"Live Chat Text\nlc1,{ME[0]},{iso(BASE + 40)},0,{vid(6)},"
                                          '"{""text"":""hello chat""}"\n')
    files["clips/clips.csv"] = ("Clip ID,Time Created,Title,Video ID 1,Start Time 1,Duration 1\n"
                                f'clip1,{iso(BASE + 50)},"{{""text"":""best part""}}",{vid(7)},23.9 min,14.2 s\n')
    files["music (library and uploads)/music library songs.csv"] = (
        f"Video ID,Song Title,Album Title,Artist Name 1\n{vid(8)},Song,Album,Artist\n")
    files["video metadata/videos.csv"] = (
        "Video ID,Approx Duration (ms),Video Audio Language,Video Category,Video Description (Original),"
        "Channel ID,Video Title (Original),Privacy,Video State,Video Create Timestamp,Video Publish Timestamp\n"
        f"{vid(9)},58000,en,Gaming,Desc,{ME[0]},My upload,Public,Processed,{iso(BASE)},{iso(BASE + 5)}\n")
    return files


def rows(lib, sql, params=()):
    return [dict(r) for r in lib.history.read().execute(sql, params)]


def test_parser_reads_every_kind():
    members = {f"Takeout/YouTube and YouTube Music/{k}": v.encode() for k, v in lists_files().items()}
    parsed = parse(members)
    counts = parsed.counts()
    assert counts == {"playlist": 3, "playlist_video": 5, "subscription": 2, "comment": 3, "live_chat": 1,
                      "clip": 1, "music": 1, "upload": 1}
    by_pl = {}
    for i in parsed.items:
        if i.kind == "playlist_video":
            by_pl.setdefault(i.parent_id, []).append((i.position, i.video_id))
    # Case-only twins each get their own file.
    assert by_pl == {"PLone": [(1, vid(1)), (2, vid(2))], "PLtwin": [(1, vid(3))],
                     "PLwl": [(1, vid(4)), (2, vid(1))]}
    c2 = next(i for i in parsed.items if i.item_id == "c2")
    assert c2.text == "at 1:02" and c2.parent_id == "c0"
    clip = next(i for i in parsed.items if i.kind == "clip")
    assert clip.title == "best part" and clip.data == {"start_s": 1434.0, "duration_s": 14.2}
    assert segments("not json") == [{"text": "not json"}]
    assert parsed.families() == ",clips,comments,live_chats,music,playlists,subscriptions,uploads,"


def test_unmatched_playlist_file_is_kept():
    files = lists_files()
    files["playlists/Gone-videos.csv"] = "Video ID,Playlist Video Creation Timestamp\nabcdefghijk,\n"
    parsed = parse({f"Takeout/YouTube and YouTube Music/{k}": v.encode() for k, v in files.items()})
    orphan = next(i for i in parsed.items if i.kind == "playlist" and i.title == "Gone")
    assert orphan.item_id.startswith("file:") and parsed.warnings
    assert any(i.parent_id == orphan.item_id for i in parsed.items if i.kind == "playlist_video")


def test_import_stores_lists_without_touching_history(library, tmp_path):
    a = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", watch=[watch_cell(vid(1), BASE)],
                     channel=ME, extra=lists_files())
    r = import_archive(library, a)
    assert r.status == "imported" and "3 playlists" in r.message and "5 playlist entries" in r.message
    assert totals(library) == 1
    shown = rows(library, "SELECT kind, count(*) AS n FROM shown_list_items GROUP BY kind")
    assert {s["kind"]: s["n"] for s in shown}["playlist_video"] == 5


def test_lists_only_archive_and_channel_only_archive(library, tmp_path):
    only = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", channel=ME, extra=lists_files())
    info = inspect_archive(library, only)
    assert not info["has_history"] and info["has_lists"] and info["lists"]["comment"] == 3
    r = import_archive(library, only)
    assert r.status == "imported" and r.rebuild is None
    assert rows(library, "SELECT count(*) AS n FROM events")[0]["n"] == 0
    assert import_archive(library, only).status == "duplicate"
    chan = make_archive(tmp_path, "c takeout-20250401T100000Z-1-001.zip", channel=("UC" + "z" * 22, "Z"))
    assert import_archive(library, chan).status == "no_history"


def test_stored_imports_are_read_later(library, tmp_path):
    a = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", watch=[watch_cell(vid(1), BASE)],
                     channel=ME, extra=lists_files())
    import_archive(library, a)
    with library.history.write() as conn:              # as if imported before lists were read
        conn.execute("DELETE FROM list_items")
        conn.execute("DELETE FROM list_reads")
    before = totals(library)
    result = read_pending_lists(library)
    assert result["imports"] == 1 and result["counts"]["comment"] == 3
    assert read_pending_lists(library)["imports"] == 0
    assert totals(library) == before
    # Re-importing the same zip now changes nothing.
    assert import_archive(library, a).status == "duplicate"


def test_same_history_new_lists_and_snapshots(library, tmp_path):
    old = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", watch=[watch_cell(vid(1), BASE)],
                       channel=ME, extra=lists_files())
    newer_lists = lists_files(playlists=(("PLwl", "Watch later", [4]),), subs=((SUB_B, "Beta"),),
                              comments=[("c3", BASE + 30, vid(5), '{"text":"edited"}', ""),
                                        ("c4", BASE + 60, vid(1), '{"text":"new"}', "")])
    new = make_archive(tmp_path, "me takeout-20250901T100000Z-1-001.zip", watch=[watch_cell(vid(1), BASE)],
                       channel=ME, extra=newer_lists)
    assert import_archive(library, old).status == "imported"
    info = inspect_archive(library, new)
    assert info["duplicate_of"] is None and info.get("lists_only")
    r = import_archive(library, new)
    assert r.status == "imported" and r.account_label == "me"
    assert totals(library) == 1
    conn = library.history.read()
    # Snapshot kinds come from the newest export only.
    assert [p["item_id"] for p in hl.playlists(conn, Filters())["rows"]] == ["PLwl"]
    assert [s["channel_id"] for s in hl.subscriptions(conn, Filters())["rows"]] == [SUB_B]
    # Comments are the union of both exports, the newest text kept.
    com = {c["item_id"]: c for c in hl.messages(conn, Filters(), "comment", "UTC")["rows"]}
    assert set(com) == {"c1", "c2", "c3", "c4"} and com["c3"]["text"] == "edited"


def test_emptied_list_is_not_replaced_by_older_one(library, tmp_path):
    old = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", watch=[watch_cell(vid(1), BASE)],
                       channel=ME, extra=lists_files())
    files = lists_files()
    files["subscriptions/subscriptions.csv"] = "Channel Id,Channel Url,Channel Title\n"
    new = make_archive(tmp_path, "me takeout-20250901T100000Z-1-001.zip", watch=[watch_cell(vid(2), BASE)],
                       channel=ME, extra=files)
    import_archive(library, old)
    import_archive(library, new)
    assert hl.subscriptions(library.history.read(), Filters())["total"] == 0


def test_list_pages(library, tmp_path):
    a = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip",
                     watch=[watch_cell(vid(1), BASE + 5000), watch_cell(vid(1), BASE + 6000)],
                     channel=ME, extra=lists_files())
    import_archive(library, a)
    acc = library.history.read().execute("SELECT id FROM accounts").fetchone()[0]
    conn = library.history.read()
    pls = {p["item_id"]: p for p in hl.playlists(conn, Filters())["rows"]}
    assert pls["PLone"]["videos"] == 2 and pls["PLone"]["watched"] == 1 and pls["PLone"]["account_id"] == acc
    detail = hl.playlist(conn, "PLwl")
    assert detail["title"] == "Watch later"
    items = hl.playlist_videos(conn, "PLwl")["rows"]
    assert [(i["position"], i["video_id"], i["watches"]) for i in items] == [(1, vid(4), 0), (2, vid(1), 2)]
    assert items[1]["per_account"] == {str(acc): 2} and items[0]["per_account"] == {}
    assert hl.playlists(conn, Filters(accounts=[acc + 1]))["total"] == 0
    subs = hl.subscriptions(conn, Filters())["rows"]
    assert {s["channel_id"] for s in subs} == {SUB_A, SUB_B} and all(s["watches"] == 0 for s in subs)
    msgs = hl.messages(conn, Filters(), "comment", "UTC")
    assert msgs["total"] == 3 and msgs["rows"][0]["item_id"] == "c3" and msgs["rows"][1]["is_reply"]
    assert hl.messages(conn, Filters(q="comma"), "comment", "UTC")["total"] == 1
    # Table sorts: oldest first reverses the default, and every row carries its video's watch count.
    oldest = hl.messages(conn, Filters(), "comment", "UTC", desc=False)["rows"]
    assert [m["item_id"] for m in oldest] == [m["item_id"] for m in reversed(msgs["rows"])]
    assert all("watches" in m for m in hl.messages(conn, Filters(), "comment", "UTC", sort="watches")["rows"])
    day = __import__("datetime").datetime.fromtimestamp(BASE, __import__("datetime").UTC).date().isoformat()
    assert hl.messages(conn, Filters(start=day, end=day), "comment", "UTC")["total"] == 3
    assert hl.messages(conn, Filters(start="2030-01-01"), "comment", "UTC")["total"] == 0
    assert hl.messages(conn, Filters(), "live_chat", "UTC")["rows"][0]["text"] == "hello chat"
    assert hl.saved(conn, Filters(), "clip")["rows"][0]["video_id"] == vid(7)
    assert hl.saved(conn, Filters(), "music")["rows"][0]["title"] == "Song"
    assert hl.saved(conn, Filters(), "upload")["rows"][0]["title"] == "My upload"
    found = hl.for_video(conn, vid(5))
    assert len(found["comments"]) == 2 and found["playlists"] == []
    found = hl.for_video(conn, vid(1))
    assert {p["playlist_id"] for p in found["playlists"]} == {"PLone", "PLwl"}
    assert hl.subscribed_by(conn, SUB_A) == [acc]


def test_playlist_union(library, tmp_path):
    a = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", watch=[watch_cell(vid(1), BASE)],
                     channel=ME, extra=lists_files())
    import_archive(library, a)
    conn = library.history.read()
    # vid(1) is in PLone (added BASE+1001) and in Watch later (also BASE+1001); PLwl holds 4 and 1.
    every = hl.playlist_union(conn, Filters())
    assert every["total"] == 4 and every["entries"] == 5 and every["in_several"] == 1
    one = next(r for r in every["rows"] if r["video_id"] == vid(1))
    assert {p["playlist_id"] for p in one["playlists"]} == {"PLone", "PLwl"}
    assert one["first_added_s"] == BASE + 1001 and one["watches"] == 1
    chosen = hl.playlist_union(conn, Filters(), ["PLone", "PLtwin"], sort="added", desc=False)
    assert [r["video_id"] for r in chosen["rows"]] == [vid(1), vid(2), vid(3)]
    assert chosen["in_several"] == 0
    several = hl.playlist_union(conn, Filters(), min_playlists=2)
    assert [r["video_id"] for r in several["rows"]] == [vid(1)]


def test_list_routes(library, tmp_path):
    from fastapi.testclient import TestClient

    from youtube_memoir.web.app import create_app
    a = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", watch=[watch_cell(vid(1), BASE)],
                     channel=ME, extra=lists_files())
    import_archive(library, a)
    client = TestClient(create_app(library), base_url="http://127.0.0.1")
    assert client.get("/api/playlists").json()["total"] == 3
    assert client.get("/api/playlists/PLwl").json()["playlist"]["title"] == "Watch later"
    assert client.get("/api/playlists/PLwl/videos").json()["total"] == 2
    assert client.get("/api/playlists/nope").status_code == 404
    assert client.get("/api/playlist-videos?ids=PLone,PLwl&min_playlists=2").json()["total"] == 1
    assert client.get("/api/subscriptions?sort=name&desc=false").json()["rows"][0]["name"] == "Alpha"
    assert client.get("/api/comments?kind=comment").json()["total"] == 3
    assert client.get("/api/saved?kind=clip").json()["total"] == 1
    # A video known only from a playlist has a page.
    page = client.get(f"/api/videos/{vid(4)}")
    assert page.status_code == 200 and page.json()["lists"]["playlists"][0]["title"] == "Watch later"
    assert page.json()["summary"] is None
    chan = client.get(f"/api/channels/{SUB_A}")
    assert chan.status_code == 200 and chan.json()["subscribed_by"]
    assert client.get("/api/status").json()["lists_pending"] == 0


def test_lists_job_from_route(library, tmp_path):
    from fastapi.testclient import TestClient

    from youtube_memoir.web.app import create_app
    a = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", watch=[watch_cell(vid(1), BASE)],
                     channel=ME, extra=lists_files())
    import_archive(library, a)
    with library.history.write() as conn:
        conn.execute("DELETE FROM list_items")
        conn.execute("DELETE FROM list_reads")
    app = create_app(library)
    client = TestClient(app, base_url="http://127.0.0.1")
    assert client.get("/api/status").json()["lists_pending"] == 1
    job = client.post("/api/jobs", json={"kind": "lists"}, headers={"X-Memoir": "1"}).json()["job_id"]
    app.state.jobs.wait_idle()
    done = [j for j in client.get("/api/jobs").json() if j["id"] == job][0]
    assert done["state"] == "done", done
    assert client.get("/api/status").json()["lists_pending"] == 0


def test_missing_source_is_recorded_and_skipped(library, tmp_path):
    a = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", watch=[watch_cell(vid(1), BASE)],
                     channel=ME, extra=lists_files())
    import_archive(library, a)
    with library.history.write() as conn:
        conn.execute("DELETE FROM list_items")
        conn.execute("DELETE FROM list_reads")
    for f in library.sources_dir.glob("*.zip"):
        f.write_bytes(b"not a zip")
    result = read_pending_lists(library)
    assert result["failed"] and read_pending_lists(library)["imports"] == 0
    files = json.loads(rows(library, "SELECT files FROM list_reads")[0]["files"])
    assert files["warnings"]


def test_folder_archive_lists(library, tmp_path):
    z = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", watch=[watch_cell(vid(1), BASE)],
                     channel=ME, extra=lists_files())
    folder = tmp_path / "me takeout-20250401T100000Z-1-001"
    with zipfile.ZipFile(z) as zf:
        zf.extractall(folder)
    assert import_archive(library, folder).status == "imported"
    assert hl.playlists(library.history.read(), Filters())["total"] == 3
