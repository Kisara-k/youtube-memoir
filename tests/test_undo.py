"""Undo from a notification: everything comes back, twice is harmless, and newer changes are kept."""

from conftest import BASE, make_archive, vid, watch_cell
from fastapi.testclient import TestClient

from youtube_memoir.history.importer import import_archive
from youtube_memoir.web.app import create_app

H = {"X-Memoir": "1"}


def _events(library):
    rows = library.history.read().execute(
        """SELECT account_id, kind, item_key, time_s, multiplicity FROM events
           WHERE merged_into IS NULL ORDER BY 1, 2, 3, 4""")
    return [tuple(r) for r in rows]


def _setup(library, tmp_path):
    a = make_archive(tmp_path, "a takeout-20250401T100000Z-1-001.zip",
                     [watch_cell(vid(n), BASE + n * 9000) for n in range(1, 5)])
    b = make_archive(tmp_path, "b takeout-20250401T100000Z-1-001.zip",
                     [watch_cell(vid(n), BASE + n * 9000 + 50) for n in range(3, 8)])
    first, second = import_archive(library, a, label="A"), import_archive(library, b, label="B")
    client = TestClient(create_app(library, allowed_hosts=["testserver"]), headers=H)
    return client, first.account_id, second.account_id


def test_undo_of_a_moved_import(library, tmp_path):
    client, a, b = _setup(library, tmp_path)
    other = make_archive(tmp_path, "c takeout-20250401T100000Z-1-001.zip", [watch_cell(vid(9), BASE)])
    c = import_archive(library, other, label="C").account_id
    before = _events(library)
    imp = next(i["id"] for i in client.get("/api/imports").json() if i["account_id"] == b)
    url = f"/api/imports/{imp}/move"
    assert client.post(url, json={"account_id": a}).status_code == 200
    assert _events(library) != before
    for _ in range(2):
        assert client.post(url, json={"account_id": b, "was": a}).status_code == 200
        assert _events(library) == before
    client.post(url, json={"account_id": c})
    refused = client.post(url, json={"account_id": b, "was": a})
    assert refused.status_code == 400 and "changed since" in refused.json()["detail"]
    assert next(i for i in client.get("/api/imports").json() if i["id"] == imp)["account_id"] == c


def test_undo_of_a_rename(library, tmp_path):
    client, a, _ = _setup(library, tmp_path)
    url = f"/api/accounts/{a}"

    def name():
        return next(x["label"] for x in client.get("/api/accounts").json() if x["id"] == a)
    client.patch(url, json={"label": "New"})
    for _ in range(2):
        assert client.patch(url, json={"label": "A", "was": "New"}).status_code == 200
        assert name() == "A"
    client.patch(url, json={"label": "Newer"})
    assert client.patch(url, json={"label": "A", "was": "New"}).status_code == 400
    assert name() == "Newer"


def test_undo_of_a_review_decision(library, tmp_path):
    client, a, _ = _setup(library, tmp_path)
    again = make_archive(tmp_path, "a takeout-20250501T100000Z-1-001.zip",
                         [watch_cell(vid(n), BASE + n * 9000 + (1500 if n == 2 else 0)) for n in range(1, 5)])
    import_archive(library, again, account_id=a)
    pair = client.get("/api/near-pairs").json()[0]
    assert pair["status"] == "pending"
    before = _events(library)
    body = {k: pair[k] for k in ("account_id", "kind", "item_key", "time_a", "time_b")}
    url = "/api/near-pairs/decide"
    client.post(url, json={**body, "decision": "merge"})
    assert _events(library) != before
    for _ in range(2):
        r = client.post(url, json={**body, "decision": None, "was": "merge"})
        assert r.status_code == 200 and r.json()[0]["status"] == "pending"
        assert _events(library) == before
    client.post(url, json={**body, "decision": "keep"})
    assert client.post(url, json={**body, "decision": None, "was": "merge"}).status_code == 400
    assert client.get("/api/near-pairs").json()[0]["status"] == "kept"
