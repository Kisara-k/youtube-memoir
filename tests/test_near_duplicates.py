from conftest import BASE, make_archive, totals, vid, watch_cell

from youtube_memoir.history.accounts import decide_pair
from youtube_memoir.history.importer import import_archive

CH = ("UC" + "4" * 22, "Me")


def _pairs(library):
    return [dict(r) for r in library.history.read().execute(
        "SELECT item_key, distance, status FROM near_pairs ORDER BY distance")]


def test_auto_merge_and_review(library, tmp_path):
    common = [watch_cell(vid(i), BASE + i * 3600) for i in range(10)]
    a = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", channel=CH,
                     watch=common + [watch_cell(vid(50), BASE + 1000), watch_cell(vid(51), BASE + 2000)])
    b = make_archive(tmp_path, "me takeout-20250501T100000Z-1-001.zip", channel=CH,
                     watch=common + [watch_cell(vid(50), BASE + 1004), watch_cell(vid(51), BASE + 2000 + 1800)])
    import_archive(library, a)
    import_archive(library, b)
    pairs = _pairs(library)
    # Defaults: merged automatically up to 10 min, offered for review up to 2 h.
    assert [(p["item_key"], p["distance"], p["status"]) for p in pairs] == [
        (vid(50), 4, "auto"), (vid(51), 1800, "pending")]
    # 10 common + vid50 merged into one + vid51 still counted twice until reviewed.
    assert totals(library) == 13

    acc = library.history.read().execute("SELECT id FROM accounts").fetchone()[0]
    decide_pair(library, acc, "watch", vid(51), BASE + 2000, BASE + 3800, "merge")
    assert totals(library) == 12
    # Undo the automatic merge: keep both. Survives rebuilds.
    decide_pair(library, acc, "watch", vid(50), BASE + 1000, BASE + 1004, "keep")
    assert totals(library) == 13
    assert {p["status"] for p in _pairs(library)} == {"kept", "merged"}


def test_same_export_events_are_never_paired(library, tmp_path):
    a = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", channel=CH,
                     watch=[watch_cell(vid(1), BASE), watch_cell(vid(1), BASE + 3)])
    import_archive(library, a)
    assert _pairs(library) == [] and totals(library) == 2


def test_same_zip_in_different_import_rows_invalidates_merge(library, tmp_path):
    library.update_settings({"extra_tz_offsets": {"CONTROL": 330}})
    common = [watch_cell(vid(1), BASE).replace(" IST", " CONTROL"),
              watch_cell(vid(2), BASE + 5000).replace(" IST", " CONTROL")]
    time_a, time_b = BASE + 1000, BASE + 1060
    source = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", channel=CH,
                          watch=[*common, watch_cell(vid(3), time_a)])
    first = import_archive(library, source)
    import_archive(library, make_archive(
        tmp_path, "me takeout-20250501T100000Z-1-001.zip", channel=CH,
        watch=[*common, watch_cell(vid(3), time_b), watch_cell(vid(4), BASE + 2000)]))
    decide_pair(library, first.account_id, "watch", vid(3), time_a, time_b, "merge")
    assert totals(library) == 4

    # The changed timestamp yields a different history fingerprint for identical ZIP bytes.
    library.update_settings({"extra_tz_offsets": {"CONTROL": 330, "IST": 329}})
    assert import_archive(library, source).status == "imported"
    assert _pairs(library) == [{"item_key": vid(3), "distance": 60, "status": "stale"}]
    assert totals(library) == 5

    decide_pair(library, first.account_id, "watch", vid(3), time_a, time_b, None)
    assert _pairs(library) == [] and totals(library) == 5


def test_outside_coverage_is_not_paired(library, tmp_path):
    a = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", channel=CH,
                     watch=[watch_cell(vid(1), BASE), watch_cell(vid(2), BASE + 5000)])
    # The second export starts after vid1's first watch, so it cannot vouch for or against it.
    b = make_archive(tmp_path, "me takeout-20250501T100000Z-1-001.zip", channel=CH,
                     watch=[watch_cell(vid(1), BASE + 4), watch_cell(vid(2), BASE + 5000)])
    import_archive(library, a)
    import_archive(library, b)
    assert _pairs(library) == []
    assert totals(library) == 3
