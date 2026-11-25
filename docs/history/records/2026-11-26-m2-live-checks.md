---
id: 2026-11-26-m2-live-checks
title: Live checks against YouTube services (milestone M2)
date: 2026-11-26
kind: finding
summary: Key works; subset details took 99 units in 47 s; oEmbed 403 means private, 404 unavailable; banners need =s0 for full size; images run four at a time without throttling
tags: [images, catalog, performance]
---

# Live checks against YouTube services (milestone M2)

## Context
M1 verified the catalog and image archive against mocked services only. M2 checks real behaviour
with light use of the owner's API key, on the test library (a subset of four archives).

## What happened
**API key and details.** `youtube-memoir api-key test` succeeded (1 unit). A details download of the
whole subset ("not downloaded yet", every watched video, channels of those videos) fetched 3,401 of
3,491 videos and 1,445 channels in 47 s for 99 units. The channel step grew from 777 planned to 1,445
channels: the API names channels Takeout did not record, which are picked up after the video step.

**Availability.** 90 videos were not returned by the API. oEmbed answered 403 for 46 and 404 for 44
(never 401 or 400). Eight of each were compared with the watch page's own playability status:
403 = "Private video" (8 of 8); 404 = "Video unavailable" or "This video is unavailable" (8 of 8),
which covers deleted and terminated videos alike. The existing classification (403 private, 404
unavailable) is right; deleted cannot be told apart from other removals.

**Channel fields.** All 1,445 channels returned a profile picture URL (yt3.ggpht.com, 800x800); 1,272
returned `brandingSettings.image.bannerExternalUrl` despite its deprecation.

**Images.**

| Run | Owners | Requests | Data | Time | Retries / 429 |
|---|---|---|---|---|---|
| Videos one at a time, watched 4 or more times | 68 | 312 | 10.1 MB | 154 s | 0 / 0 |
| Videos four in flight, stopped by hand | 28 | 118 | 3.7 MB | 17 s | 0 / 0 |
| Same selection, started again | 41 | 188 | 4.7 MB | 26 s | 0 / 0 |
| Channels watched 8 or more times, banner as given | 26 | 51 | 3.7 MB | 9 s | 0 / 0 |
| Same channels again, banner at full size | 26 | 51 | 22.5 MB | 30 s | 0 / 0 |

Videos: about 4.6 requests and 148 KB each. The banner URL without a size suffix serves a 512x288
preview; `=s0` serves the original upload (2048 to 2560 px wide, about 900 KB, PNG up to 2 MB).
Profile pictures were confirmed unchanged with 304 answers on the second channel run.

## Attempts and outcomes
- Images run with four requests in flight (`downloads.IMAGE_WORKERS`).
- Banners are requested with `=s0` (`media.images.full_size`); addresses that set a size are kept.
- Planning figures updated: 148 KB and 2.3 s per video, about 950 KB and 4.6 s per channel (divided
  by the four workers), 0.5 s per quota unit.

## Evidence
- Verified: job results above (requests, bytes, retries, 429 answers, oEmbed codes, units).
- Verified: sampled watch pages for the oEmbed codes; stored image sizes in `thumbnails.sqlite`.
- In the test library, 25 channels also keep the 512x288 banner preview from before the fix as an
  earlier version; libraries created after the fix do not get it.

## Follow-up
- Whether profile picture and banner URLs change when the picture changes needs observation over
  time (a later recheck will show it as a new URL or a new version).
- Watch for 429 answers on the full library; lower `IMAGE_WORKERS` if they appear.
- Full data set import and timing (T13) waits for the owner.
