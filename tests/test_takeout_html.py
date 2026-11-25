import pytest
from conftest import BASE, document, other_cell, search_cell, vid, watch_cell

from youtube_memoir.takeout.html import TakeoutFormatError, convert_html
from youtube_memoir.takeout.records import normalize


def test_watch_record_matches_takeout_json_form():
    rec = convert_html(document([watch_cell(vid(1), BASE, "Calculus Day 08",
                                            ("UC" + "a" * 22, "Teacher"))]))[0]
    assert rec == {
        "header": "YouTube",
        "title": "Watched Calculus Day 08",
        "titleUrl": f"https://www.youtube.com/watch?v={vid(1)}",
        "subtitles": [{"name": "Teacher", "url": "https://www.youtube.com/channel/UC" + "a" * 22}],
        "time": "2025-03-01T12:00:00Z",
        "products": ["YouTube"],
        "activityControls": ["YouTube watch history"],
    }


def test_search_record():
    rec = convert_html(document([search_cell("we're wanted men", BASE + 5)]))[0]
    assert rec["title"] == "Searched for we're wanted men"
    assert rec["titleUrl"].endswith("search_query=we%27re+wanted+men")
    assert "subtitles" not in rec
    obs = normalize(rec)
    assert obs.kind == "search" and obs.item_key == "we're wanted men"


def test_ad_record_uses_description_and_details():
    rec = convert_html(document([watch_cell(vid(2), BASE, "Promo", ad=True)]))[0]
    assert rec["description"] == "Watched at 3:33 AM"
    assert rec["details"] == [{"name": "From Google Ads"}]
    assert rec["products"] == ["YouTube"]
    assert "subtitles" not in rec
    assert normalize(rec).is_ad


def test_every_activity_type_is_accepted():
    cells = [
        other_cell('Viewed\xa0<a href="https://www.youtube.com/post/Ugkx1">a post</a><br>'
                   '<a href="https://www.youtube.com/channel/UC' + "b" * 22 + '">Chan</a>', BASE),
        other_cell('Visited\xa0<a href="https://www.google.com/url?q=market://x">market://x</a>',
                   BASE + 1, ["From Google Ads"]),
        other_cell("Used Shorts creation tools", BASE + 2),
        watch_cell(vid(3), BASE + 3, title=None, channel=None),
    ]
    recs = convert_html(document(cells))
    kinds = [normalize(r).kind for r in recs]
    assert kinds == ["post", "visit", "other", "watch"]
    removed = normalize(recs[3])
    assert removed.title is None and removed.video_id == vid(3)


def test_invisible_only_title_is_treated_as_missing():
    rec = convert_html(document([watch_cell(vid(6), BASE, "‪")]))[0]
    assert normalize(rec).title is None


def test_music_platform():
    obs = normalize(convert_html(document([watch_cell(vid(4), BASE, music=True)]))[0])
    assert obs.platform == "music" and obs.video_id == vid(4)


def test_unknown_timezone_stops_with_record_number():
    text = document([watch_cell(vid(5), BASE)]).replace(" IST<br>", " XYZT<br>")
    with pytest.raises(TakeoutFormatError, match="Record 1: Unknown time zone abbreviation 'XYZT'"):
        convert_html(text)
    # 17:30 local wall time (written for IST) read as UTC+01:00 is 16:30 UTC.
    assert convert_html(text, {"XYZT": 60})[0]["time"] == "2025-03-01T16:30:00Z"


def test_not_a_history_file():
    with pytest.raises(TakeoutFormatError, match="No Google Takeout history records"):
        convert_html("<html><body>nothing</body></html>")
