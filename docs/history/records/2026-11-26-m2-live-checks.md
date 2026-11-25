---
id: 2026-11-26-m2-live-checks
title: Live checks against YouTube services (milestone M2)
date: 2026-11-26
kind: finding
summary: Real image downloads on the test subset; one at a time was 2.3 s per video, four in flight 0.6-0.7 s, no throttling. API checks wait for the key
tags: [images, catalog, performance]
---

# Live checks against YouTube services (milestone M2)

## Context
M1 verified the catalog and image archive against mocked services only. M2 checks real behaviour:
image request rates, oEmbed answers for private and deleted videos, the channel banner field and
quota use, with light use of the owner's API key.

## What happened
Image downloads on the test library (subset of four archives), started from the Downloads page:

| Run | Videos | Requests | Data | Time | Retries / 429 |
|---|---|---|---|---|---|
| One at a time, watched 4 or more times | 68 | 312 | 10.1 MB | 154 s | 0 / 0 |
| Four in flight, watched 3 or more times, stopped by hand | 28 | 118 | 3.7 MB | 17 s | 0 / 0 |
| Same selection, started again | 41 | 188 | 4.7 MB | 26 s | 0 / 0 |

About 4.6 requests and 148 KB per video (most videos offer the 1280x720 main image and frame 1).
One at a time the time is almost all round trips (about 0.5 s per request including the 0.1 s spacing).

## Attempts and outcomes
Images now run with four requests in flight (`downloads.IMAGE_WORKERS`), each still spaced by the
fetcher's delay; planning figures were updated to 148 KB and 2.3 s per video divided by the workers.
Stop ended the run after the items in flight; starting again downloaded exactly the 41 remaining.

## Evidence
- Verified: the three runs above (job results record requests, bytes, retries and 429 answers).
- Not yet run: YouTube Data API calls, oEmbed codes for private and deleted videos, the banner field.
  The key could not be read from the project's `.env` by the coding agent (blocked by the secret
  guard); the owner stores it with `youtube-memoir api-key set --from-env-file .env`.

## Follow-up
- Run the details download on the subset with the key and record oEmbed codes, banner presence and
  quota use here.
- Watch for 429 answers on large image runs (the full library); lower `IMAGE_WORKERS` if they appear.
