---
id: 2026-11-26-download-concurrency
title: Parallel requests for downloads, configurable per download
date: 2026-11-26
kind: decision
summary: Details run 8 API calls at once and images 12 by default, set per download next to its filters; chosen by rule of thumb from network-dependent measurements
tags: [performance, images, catalog]
decided-by: agent
---

# Parallel requests for downloads, configurable per download

## Context
Image downloads ran four at a time; details ran one API call (and one availability check) at a
time. A full details run uses about 10% of the daily quota, so time, not quota, is what parallel calls
can improve. The owner asked for defaults based on real measurements, without extensive benchmarking
of network-dependent figures, and left the placement open: "if appropriate, put that configuration in
the same location as you set the filters conditions" (2026-11-25).

## Decision
- One shared runner (`parallel.py`) keeps up to N items in flight and handles results on the
  calling thread. Details run N API batches at once, plus availability checks in parallel; images
  run N videos or channels at once.
- N is `workers` in each download's saved selection, set on the Downloads page next to the filters
  (1 to 32). Defaults: details 8, images 12.
- The API client retries rate-limit answers (403 `rateLimitExceeded`, 429) and server errors with
  back-off, and charges the quota ledger before every attempt; daily quota still stops the download.
- The HTTP client keeps up to 64 connections alive (the httpx default of 20 made threads beyond 20
  reconnect for every request). Downloads use a 10 s timeout (time without data, not total time),
  so a stalled request is retried rather than holding a worker for 30 s.

## Measurements (test library, real network, this machine)
- New images, 40 to 60 videos per level: 2.64 s per video at 1; about 1.0 at 2 to 4; 0.42 to 0.55
  at 8; 0.25 to 0.43 at 12; 0.27 to 0.62 at 16; about 0.47 at 24; 3.6 at 32 with 53 network
  retries (before the connection pool fix). Throughput levelled at about 0.5 MB/s from 12 workers,
  which looks like the connection's bandwidth.
- Rechecks (304 answers): about 21 requests/s from 24 workers, also at 32 after the pool fix.
- Profiling showed most variance came from stragglers: most videos took under a second, single
  requests stalled for up to 18.5 s. Small runs were dominated by them.
- Details: 6 API calls in 2.6 s at 1 worker and 1.1 s at 8; 90 availability checks in 1.8 s at 8
  (about 22 s one at a time). No throttling or retries.

## Alternatives considered
- Adaptive concurrency (raise until errors): more moving parts; a setting with a sensible default
  and back-off on errors is enough for one local user.
- A global setting: the two downloads hit different services with different limits, so each has
  its own next to its filters.

## Consequences
- Estimates use the observed speed-up per kind and assume no gain above the last measured point.
- Figures depend on the network; a slower connection may prefer fewer image workers.
