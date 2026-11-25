from conftest import BASE, make_archive, vid, watch_cell

from youtube_memoir.backup import backup
from youtube_memoir.history import insights
from youtube_memoir.history.accounts import set_timezone
from youtube_memoir.history.importer import import_archive
from youtube_memoir.library import Library, LibraryLockedError


def test_backup_and_timezone(library, tmp_path):
    import_archive(library, make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip",
                                         watch=[watch_cell(vid(1), BASE)]))
    out = backup(library)
    assert {f["file"] for f in out["files"]} == {"history.sqlite", "catalog.sqlite"}
    # BASE is 12:00 UTC: 17:30 in Kolkata, 12:00 in UTC.
    def hours():
        return [c["hour"] for c in insights.heatmap(library.history.read(), insights.Filters(), "watch")]

    assert hours() == [17]
    set_timezone(library, "UTC")
    assert hours() == [12]


def test_library_lock_is_exclusive(library):
    try:
        Library(library.root)
    except LibraryLockedError:
        pass
    else:
        raise AssertionError("a second process-level library handle must be refused")
