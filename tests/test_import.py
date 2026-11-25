import shutil
import zipfile

from conftest import BASE, make_archive, search_cell, totals, vid, watch_cell, watch_json

from youtube_memoir.history.importer import import_archive, inspect_archive


def test_html_json_and_empty_archives(library, tmp_path):
    html = make_archive(tmp_path, "alpha takeout-20250401T100000Z-1-001.zip",
                        watch=[watch_cell(vid(1), BASE), watch_cell(vid(2), BASE + 60)],
                        search=[search_cell("cats", BASE + 30)],
                        channel=("UC" + "1" * 22, "Alpha"))
    js = make_archive(tmp_path, "beta takeout-20250401T100000Z-1-001.zip",
                      watch=[watch_json(vid(3), BASE + 120)], fmt="json")
    empty = tmp_path / "gamma takeout-20250401T100000Z-1-001.zip"
    with zipfile.ZipFile(empty, "w") as zf:
        zf.writestr("Takeout/YouTube and YouTube Music/channels/channel.csv",
                    "Channel ID,Channel Title (Original),Channel Visibility\nUC" + "9" * 22 + ",G,Public\n")

    r1 = import_archive(library, html)
    assert r1.status == "imported" and r1.account_label == "alpha"
    r2 = import_archive(library, js)
    assert r2.status == "imported" and r2.account_label == "beta"
    r3 = import_archive(library, empty)
    assert r3.status == "no_history" and "no watch or search history found" in r3.message
    assert totals(library) == 3
    assert totals(library, "search") == 1
    # Original archives are kept in the library.
    assert len(list(library.sources_dir.glob("*.zip"))) == 2
    ev = library.history.read().execute(
        "SELECT time_ms FROM events WHERE video_id = ?", (vid(3),)).fetchone()
    assert ev["time_ms"] == 123


def test_channel_id_matches_existing_account(library, tmp_path):
    ch = ("UC" + "2" * 22, "Mine")
    a = make_archive(tmp_path, "one takeout-20250401T100000Z-1-001.zip",
                     watch=[watch_cell(vid(1), BASE)], channel=ch)
    b = make_archive(tmp_path, "renamed takeout-20250601T100000Z-1-001.zip",
                     watch=[watch_cell(vid(1), BASE), watch_cell(vid(2), BASE + 99)], channel=ch)
    assert import_archive(library, a).account_label == "one"
    info = inspect_archive(library, b)
    assert info["matched_account"]["label"] == "one"
    assert import_archive(library, b).account_label == "one"
    assert totals(library) == 2


def test_folder_and_zip_of_same_history_are_one_import(library, tmp_path):
    z = make_archive(tmp_path, "x takeout-20250401T100000Z-1-001.zip", watch=[watch_cell(vid(1), BASE)])
    folder = tmp_path / "extracted"
    with zipfile.ZipFile(z) as zf:
        zf.extractall(folder)
    assert import_archive(library, z).status == "imported"
    again = import_archive(library, folder)
    assert again.status == "duplicate" and "already imported" in again.message
    copy = tmp_path / "copy.zip"
    shutil.copy(z, copy)
    assert import_archive(library, copy).status == "duplicate"
    assert totals(library) == 1


def test_reparse_supersedes_without_deleting(library, tmp_path):
    from youtube_memoir.history.importer import reparse_import
    z = make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip",
                     watch=[watch_cell(vid(1), BASE), watch_cell(vid(2), BASE + 9)])
    r = import_archive(library, z)
    reparse_import(library, r.import_id)
    conn = library.history.read()
    assert conn.execute("SELECT count(*) FROM parse_runs").fetchone()[0] == 2
    assert conn.execute("SELECT count(*) FROM observations").fetchone()[0] == 4
    assert totals(library) == 2


def test_overlap_reported_without_channel_file(library, tmp_path):
    a = make_archive(tmp_path, "a takeout-20250401T100000Z-1-001.zip",
                     watch=[watch_cell(vid(i), BASE + i * 100) for i in range(10)])
    b = make_archive(tmp_path, "b takeout-20250601T100000Z-1-001.zip",
                     watch=[watch_cell(vid(i), BASE + i * 100) for i in range(12)])
    import_archive(library, a)
    info = inspect_archive(library, b)
    assert info["overlap"][0]["label"] == "a" and info["overlap"][0]["share"] > 0.8
