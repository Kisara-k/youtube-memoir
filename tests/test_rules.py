import pytest
from conftest import BASE, make_archive, vid, watch_cell

from youtube_memoir import rules
from youtube_memoir.history.importer import import_archive

X = "UC" + "x" * 22
Y = "UC" + "y" * 22


@pytest.fixture
def lib(library, tmp_path):
    a = make_archive(tmp_path, "a takeout-20250401T100000Z-1-001.zip", channel=("UC" + "a" * 22, "A"),
                     watch=[watch_cell(vid(1), BASE), watch_cell(vid(1), BASE + 100),
                            watch_cell(vid(2), BASE + 200, channel=(X, "X")),
                            watch_cell(vid(3), BASE + 300)])
    b = make_archive(tmp_path, "b takeout-20250401T100000Z-1-001.zip", channel=("UC" + "b" * 22, "B"),
                     watch=[watch_cell(vid(4), BASE), watch_cell(vid(4), BASE + 10),
                            watch_cell(vid(5), BASE + 20, channel=(Y, "Y"))])
    import_archive(library, a)
    import_archive(library, b)
    return library


def _select(lib, rule):
    sql, params = rules.compile_videos(rule)
    return sorted(r[0] for r in lib.history.read().execute(sql, params))


def test_composition(lib):
    acc_b = lib.history.read().execute("SELECT id FROM accounts WHERE label = 'b'").fetchone()[0]
    rule = {"op": "all", "items": [
        {"op": "any", "items": [{"type": "watch_count", "min": 2}, {"type": "channel", "ids": [X]}]},
        {"op": "not", "item": {"type": "account", "ids": [acc_b]}}]}
    assert _select(lib, rule) == [vid(1), vid(2)]
    assert _select(lib, {"type": "everything"}) == sorted(vid(i) for i in range(1, 6))
    assert _select(lib, {"type": "watch_count", "min": 2, "accounts": [acc_b]}) == [vid(4)]


def test_pins_and_channel_rules(lib):
    with lib.history.write() as conn:
        conn.execute("INSERT INTO pins VALUES('video', ?, 0)", (vid(3),))
        conn.execute("INSERT INTO pins VALUES('channel', ?, 0)", (Y,))
    assert _select(lib, {"op": "any", "items": [{"type": "pinned"}, {"type": "pinned_channel"}]}) == [vid(3), vid(5)]
    csql, cparams = rules.compile_channels({"type": "has_archived_videos"}, {"type": "video", "ids": [vid(2)]})
    assert [r[0] for r in lib.history.read().execute(csql, cparams)] == [X]


def test_invalid_rules_rejected(lib):
    with pytest.raises(rules.RuleError):
        rules.compile_videos({"type": "nope"})
    with pytest.raises(rules.RuleError):
        rules.compile_videos({"op": "any", "items": []})
    with pytest.raises(rules.RuleError):
        rules.compile_videos({"type": "watch_count", "min": "2"})
    with pytest.raises(rules.RuleError):
        rules.compile_videos({"type": "watched_between", "from": "yesterday"})


def test_list_rules(library, tmp_path):
    from test_extras import ME, SUB_A, SUB_B, lists_files
    a = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", watch=[watch_cell(vid(1), BASE)],
                     channel=ME, extra=lists_files())
    import_archive(library, a)
    acc = library.history.read().execute("SELECT id FROM accounts").fetchone()[0]
    # "everything" includes videos known only from lists (playlists 1-4, comments 5, chat 6, clip 7,
    # library song 8, upload 9).
    assert _select(library, {"type": "everything"}) == sorted(vid(i) for i in range(1, 10))
    assert _select(library, {"type": "playlist", "ids": ["PLwl"]}) == sorted([vid(1), vid(4)])
    assert _select(library, {"type": "playlist"}) == sorted(vid(i) for i in range(1, 5))
    assert _select(library, {"type": "list", "kinds": ["comment"]}) == [vid(1), vid(5)]
    assert _select(library, {"type": "list", "kinds": ["clip", "upload"]}) == [vid(7), vid(9)]
    assert _select(library, {"op": "not", "item": {"type": "watch_count", "min": 1}}) == sorted(
        vid(i) for i in range(2, 10))
    assert _select(library, {"op": "not", "item": {"type": "account", "ids": [acc]}}) == []
    with pytest.raises(rules.RuleError):
        rules.compile_videos({"type": "list", "kinds": ["playlist_video"]})
    _, channels = rules.select(library.history.read(), {"videos": {"type": "nothing"},
                                                        "channels": {"type": "subscribed"}})
    assert sorted(channels) == [SUB_A, SUB_B]
    _, channels = rules.select(library.history.read(), {"videos": {"type": "nothing"},
                                                        "channels": {"type": "subscribed", "accounts": [acc + 1]}})
    assert channels == []


def test_nothing_selects_none(lib):
    assert _select(lib, {"type": "nothing"}) == []
    videos, channels = rules.select(lib.history.read(), {"videos": {"type": "everything"},
                                                         "channels": {"type": "nothing"}})
    assert len(videos) == 5 and channels == []
