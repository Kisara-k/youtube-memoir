---
id: 2026-11-26-manual-downloads
title: Downloads start only by hand, on saved filters, with live progress
date: 2026-11-26
kind: decision
summary: The hourly scheduler and after-import refresh are removed; details and images download only when started on the Downloads page
tags: [catalog, images, jobs, ui]
decided-by: owner
owner-words: "For now, the only behavior for both of that should be manual triggering after configuring filters." (2026-11-25)
---

# Downloads start only by hand, on saved filters, with live progress

## Context
Milestone M1 refreshed video and channel details after every import and once an hour when items were
older than 30 days, then archived images for the archive rules. The owner asked that nothing download
on its own: both downloads are long operations and should run only when started after configuring
what to download, with clear progress.

## Decision
- No scheduler and no automatic follow-up jobs. `serve` starts a worker that only runs jobs the user
  submits; the `--no-scheduler` flag and the `auto_refresh` and `thumbnails_enabled` settings are gone.
- One Downloads page with two kinds, details and images. Each has a saved selection: a video rule, a
  channel rule (same composable rules as before) and a scope: not downloaded yet, not downloaded or
  older than N days, everything selected, or (details) only unavailable items. Starting saves it.
- Before starting, a plan shows selected and due counts, quota units and the quota left today
  (details), new storage (images) and an estimated time.
- Progress is a snapshot on the job row: phases (videos, then channels) with done and total,
  counters (downloaded, changed, unavailable, quota units; new, unchanged, removed images) and the item
  being worked on. The page shows an overall bar, a row per phase, rate, time left in the step, the
  current title and a Stop button; the navigation shows the percentage from any page.
- Stopping keeps everything downloaded; due items run oldest first, so starting again continues.
- One download per kind can be queued or running at a time.
- A video's page can start a one-off download for that video without changing the saved filters.

## Alternatives considered
- Keep the scheduler but default it off: still two ways for downloads to start, and a setting to
  explain; rejected for the simpler rule that only the user starts downloads.
- Server-sent events for progress: polling every second while a job is active is simpler and enough
  for one local user.

## Consequences
- Data goes stale unless the user starts a download; the "older than N days" scope (default from the
  `refresh_days` setting, 30) makes rechecks one click.
- The earlier image archive rules are read as the images selection when no new one is saved.
