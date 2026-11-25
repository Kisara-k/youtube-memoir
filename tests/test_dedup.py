from conftest import BASE, make_archive, totals, vid, watch_cell, watch_json

from youtube_memoir.history.importer import import_archive

CH = ("UC" + "3" * 22, "Me")


def test_reimport_and_overlap_do_not_inflate(library, tmp_path):
    cells = [watch_cell(vid(i), BASE + i * 600) for i in range(20)]
    full = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", watch=cells, channel=CH)
    assert import_archive(library, full).status == "imported"
    assert totals(library) == 20
    assert import_archive(library, full).status == "duplicate"
    # A trimmed export with overlapping dates (different file content) adds nothing new.
    trimmed = make_archive(tmp_path, "me takeout-20250301T100000Z-1-001.zip", watch=cells[5:15],
                           channel=CH)
    assert import_archive(library, trimmed).status == "imported"
    assert totals(library) == 20
    # A newer export with two genuinely new watches (one a rewatch) adds exactly two.
    newer = make_archive(tmp_path, "me takeout-20250501T100000Z-1-001.zip",
                         watch=cells + [watch_cell(vid(1), BASE + 50_000), watch_cell(vid(99), BASE + 60_000)],
                         channel=CH)
    import_archive(library, newer)
    assert totals(library) == 22


def test_event_repeated_in_watch_and_search_files_counts_once(library, tmp_path):
    # Takeout puts some events (ads, but possibly others) in both history files of one export.
    a = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip",
                     watch=[watch_cell(vid(1), BASE), watch_cell(vid(2), BASE + 50, ad=True)],
                     search=[watch_cell(vid(1), BASE), watch_cell(vid(2), BASE + 50, ad=True)], channel=CH)
    import_archive(library, a)
    rows = library.history.read().execute("SELECT video_id, multiplicity FROM events ORDER BY video_id").fetchall()
    assert [(r["video_id"], r["multiplicity"]) for r in rows] == [(vid(1), 1), (vid(2), 1)]


def test_different_videos_in_same_second_stay_separate(library, tmp_path):
    a = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip",
                     watch=[watch_cell(vid(1), BASE), watch_cell(vid(2), BASE)], channel=CH)
    import_archive(library, a)
    assert totals(library) == 2


def test_multiplicity_is_max_per_import(library, tmp_path):
    a = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip",
                     watch=[watch_cell(vid(1), BASE), watch_cell(vid(1), BASE)], channel=CH)
    b = make_archive(tmp_path, "me takeout-20250501T100000Z-1-001.zip",
                     watch=[watch_cell(vid(1), BASE), watch_cell(vid(2), BASE + 10_000)], channel=CH)
    import_archive(library, a)
    import_archive(library, b)
    count = library.history.read().execute(
        "SELECT multiplicity FROM events WHERE video_id = ?", (vid(1),)).fetchone()[0]
    assert count == 2
    assert totals(library) == 3


def test_html_and_json_exports_of_one_account_align(library, tmp_path):
    js = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip",
                      watch=[watch_json(vid(1), BASE, ms=987), watch_json(vid(2), BASE + 5, ms=1)], fmt="json")
    html = make_archive(tmp_path, "me takeout-20250501T100000Z-1-001.zip",
                        watch=[watch_cell(vid(1), BASE, "Title One"), watch_cell(vid(2), BASE + 5)])
    import_archive(library, js)
    import_archive(library, html)
    assert totals(library) == 2
    row = library.history.read().execute(
        "SELECT time_ms, title FROM events WHERE video_id = ?", (vid(1),)).fetchone()
    assert row["time_ms"] == 987 and row["title"] == "Title One"


def test_watch_without_id_adopts_matching_video(library, tmp_path):
    older = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip",
                         watch=[watch_json(vid(7), BASE, ms=None)], fmt="json")
    import_archive(library, older)
    removed = {"header": "YouTube", "title": "Watched a video that has been removed",
               "time": "2025-03-01T12:00:00Z", "products": ["YouTube"],
               "activityControls": ["YouTube watch history"]}
    newer = make_archive(tmp_path, "me takeout-20250901T100000Z-1-001.zip",
                         watch=[removed, watch_json(vid(8), BASE + 100, ms=None)], fmt="json")
    import_archive(library, newer)
    assert totals(library) == 2
