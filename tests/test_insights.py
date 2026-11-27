import random
import time

import pytest
from conftest import BASE, make_archive, search_cell, vid, watch_cell, watch_json

from youtube_memoir.history import insights
from youtube_memoir.history.importer import import_archive


def test_totals_and_account_filters(library, tmp_path):
    a = make_archive(tmp_path, "a takeout-20250401T100000Z-1-001.zip", channel=("UC" + "a" * 22, "A"),
                     watch=[watch_cell(vid(1), BASE), watch_cell(vid(2), BASE + 86400 * 40)],
                     search=[search_cell("x", BASE)])
    b = make_archive(tmp_path, "b takeout-20250401T100000Z-1-001.zip", channel=("UC" + "b" * 22, "B"),
                     watch=[watch_cell(vid(1), BASE + 5)])
    import_archive(library, a)
    import_archive(library, b)
    conn = library.history.read()
    ids = {r["label"]: r["id"] for r in insights.accounts(conn)}
    assert insights.overview(conn, insights.Filters())["totals"]["watches"] == 3
    assert insights.overview(conn, insights.Filters(accounts=[ids["b"]]))["totals"]["watches"] == 1
    rows = insights.videos(conn, insights.Filters())["rows"]
    assert rows[0]["per_account"] == {str(ids["a"]): 1, str(ids["b"]): 1}
    months = insights.timeline(conn, insights.Filters(), "watch", "month")
    assert [(m["period"], m["count"]) for m in months if m["account_id"] == ids["a"]] == [
        ("2025-03", 1), ("2025-04", 1)]
    assert insights.overview(conn, insights.Filters(start="2025-04-01"))["totals"]["watches"] == 1


def test_minimum_video_watches_filters_before_pagination(library, tmp_path):
    import_archive(library, make_archive(tmp_path, "me takeout-20250401T100000Z-1-001.zip", watch=[
        watch_cell(vid(1), BASE), watch_cell(vid(1), BASE + 900), watch_cell(vid(2), BASE),
        watch_cell(vid(3), BASE + 1800), watch_cell(vid(3), BASE + 2700)]))
    import_archive(library, make_archive(tmp_path, "you takeout-20250401T100000Z-1-001.zip", watch=[
        watch_cell(vid(2), BASE + 900)]))

    conn = library.history.read()
    account = insights.accounts(conn)[0]["id"]
    for page, expected in [(1, [vid(1)]), (2, [vid(3)]), (3, [])]:
        data = insights.videos(conn, insights.Filters(accounts=[account]), page=page, page_size=1, min_watches=2)
        assert data["total"] == 2 and [row["video_id"] for row in data["rows"]] == expected
    assert insights.videos(conn, insights.Filters(), min_watches=2)["total"] == 3


@pytest.mark.timing
def test_timing_at_full_scale(library, tmp_path):
    """N2: about 75,000 events over 36,000 videos; import and query budgets."""
    rnd = random.Random(7)
    pool = [vid(i) for i in range(36_000)]
    archives = []
    for n in range(3):
        records = [watch_json(rnd.choice(pool), BASE + i * 37 + n, ms=rnd.randrange(1000))
                   for i in range(25_000)]
        archives.append(make_archive(tmp_path, f"acc{n} takeout-20250401T100000Z-1-001.zip",
                                     watch=records, fmt="json", channel=(f"UC{n}" + "q" * 21, f"A{n}")))
    t0 = time.perf_counter()
    for a in archives:
        import_archive(library, a)
    import_seconds = (time.perf_counter() - t0) / 3
    conn = library.history.read()
    timings = {}
    for name, fn in {
        "overview": lambda: insights.overview(conn, insights.Filters()),
        "videos": lambda: insights.videos(conn, insights.Filters(), sort="watches"),
        "videos_filtered": lambda: insights.videos(conn, insights.Filters(accounts=[1], q="vid")),
        "timeline": lambda: insights.timeline(conn, insights.Filters(), "watch", "day"),
        "video_detail": lambda: insights.video_detail(conn, pool[0], insights.Filters()),
    }.items():
        t = time.perf_counter()
        fn()
        timings[name] = time.perf_counter() - t
    print(f"\nimport per 25k-record archive: {import_seconds:.2f}s; queries: "
          + ", ".join(f"{k} {v * 1000:.0f} ms" for k, v in timings.items()))
    assert import_seconds < 30
    assert max(timings.values()) < 0.5
