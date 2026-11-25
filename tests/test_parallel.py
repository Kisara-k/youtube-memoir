import threading
import time

import httpx
import pytest

from youtube_memoir import parallel
from youtube_memoir.catalog.youtube import QuotaExceeded, RateLimited, YouTubeClient


def test_runs_in_parallel_and_reports_on_caller_thread():
    seen, threads, active, peak = [], set(), [0], [0]
    lock = threading.Lock()

    def work(i):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.02)
        with lock:
            active[0] -= 1
        return i * 2

    caller = threading.get_ident()
    out = parallel.run(range(12), work, 4, lambda: False,
                       lambda i, v: (seen.append(v), threads.add(threading.get_ident())))
    assert out is None and sorted(seen) == [i * 2 for i in range(12)]
    assert peak[0] == 4 and threads == {caller}


def test_stops_on_listed_error_and_cancel_and_raises_others():
    def work(i):
        if i == 3:
            raise QuotaExceeded("quota reached")
        return i

    done = []
    assert parallel.run(range(10), work, 1, lambda: False, lambda i, v: done.append(i),
                        stop_on=(QuotaExceeded,)) == "quota reached"
    assert done == [0, 1, 2]
    assert parallel.run(range(10), lambda i: i, 2, lambda: True, lambda i, v: None) == "cancelled"
    with pytest.raises(ValueError):
        parallel.run(range(3), lambda i: (_ for _ in ()).throw(ValueError("x")), 2, lambda: False,
                     lambda i, v: None)


def test_api_client_retries_rate_limits_and_charges_each_attempt():
    answers = [httpx.Response(403, json={"error": {"errors": [{"reason": "rateLimitExceeded"}]}}),
               httpx.Response(503), httpx.Response(200, json={"items": [{"id": "a"}]})]
    client = YouTubeClient("k" * 20, httpx.Client(transport=httpx.MockTransport(lambda r: answers.pop(0))),
                           sleep=lambda s: None)
    charged = []
    client.charge = lambda: charged.append(1)
    assert client.videos(["a"]) == [{"id": "a"}]
    assert len(charged) == 3 and client.stats == {"calls": 3, "retried": 2, "throttled": 2}
    always = YouTubeClient("k" * 20, httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(429))),
                           retries=1, sleep=lambda s: None)
    with pytest.raises(RateLimited):
        always.videos(["a"])
