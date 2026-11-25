---
id: 2026-11-26-full-dataset-performance
title: Full data set import and insight query performance
date: 2026-11-26
kind: finding
summary: All eight archives import correctly (60,232 watches, 15,038 searches, 36,053 videos); the overview took 982 ms until covering indexes and grouped scans brought it to about 50 ms
tags: [performance, data, import]
---

# Full data set import and insight query performance

## Context
N2 requires overview, video table and video page responses under 500 ms with the full data set. M1
measured 321 ms on a synthetic full-size library; the real archives had not been imported.

## What happened
All eight archives were imported into the default library, one CLI run each (times include about 1 s
of start-up): ds1 12,109 records 4.0 s; fs0 110 records 0.6 s; kisara2011 6,112 records 2.0 s;
kisaradw 3,442 records 0.9 s; kisarakd no history 0.4 s; kisarakdt 2,009 records 1.1 s; novalancs
37,645 records 11.2 s; ray 13,958 records 3.9 s. 75,385 records became 75,360 events.

Totals equal independent counts from the archives: 60,232 watches, 15,038 searches, 36,053 videos,
10,077 Music watches, and per account. The overview took 982 ms and the overview for the largest
account 1,776 ms: real data has far more distinct videos per watch than the synthetic library, and
every `count(DISTINCT ...)` built a temporary sort tree and read the table row of each event.

## Attempts and outcomes
Measured on a copy of the library, median of three:
- Covering indexes per grouping (kind plus video, channel, day or lower-cased search term, then the
  filter and value columns) let totals and tables run as ordered index scans.
- Overview totals rewritten as grouped subqueries instead of `count(DISTINCT ...)`; per-account
  figures as grouped scans merged in Python; the three top-10 lists moved out of the overview
  endpoint, so the page loads them in parallel from the videos, channels and searches endpoints.
- `+account_id` in account filters keeps the planner off the unique (account, kind, ...) index.
- With `ANALYZE` statistics the planner chose worse plans (overview 480 ms); without them 51 ms. The
  migration therefore adds no statistics.
- Text filters on videos and channels walk the new index and read every row (801 ms); they now use a
  sequential table scan (`NOT INDEXED`), 100 ms.

Results over HTTP after the change: overview 144 ms (one account 75 ms), video table 129 ms, video
page 41 ms, channels 118 ms, searches 104 ms, text search 103 ms, download plans 115 to 350 ms.

## Evidence
- Verified: import output and timings above; totals against the independent counter.
- Verified: timings above (scratch timing scripts against the copy and the running server).
- Verified: on the full library, a one-video details download (2 units) and image download (4
  thumbnails, profile picture, full-size banner) worked, and saved filters stayed unchanged.

## Follow-up
None. If the planner regresses after SQLite upgrades, check plans for `USE TEMP B-TREE` and table
reads on the overview queries first.
