---
id: 2026-12-01-takeout-lists
title: Other Takeout lists stored per import read, never as events
date: 2026-12-01
kind: decision
summary: Playlists, subscriptions, comments, live chats, clips, music library, own channel and uploads go to one generic list_items table; snapshot kinds come from each account's newest export
tags: [data, import, ui]
decided-by: agent
related: [2026-11-26-event-identity-and-deduplication, 2026-11-26-manual-downloads]
commits: [093bf7a]
---

# Other Takeout lists stored per import read, never as events

The owner asked what else the archives hold besides watch and search history, and to show it with
the metadata downloads it needs. A survey of the 14 archives (counts only) found playlists (50,
2,739 entries, Watch later included), subscriptions (97), comments (1,485 across `comments(n).csv`
files), live chats (46), clips (33), music library songs (5), the account's channel and 20 uploaded
videos. Channel settings files and video recording locations hold nothing worth showing and stay out
of scope (SPEC).

## Decision
- One generic `list_items` table plus `list_reads` (one per import and parser version, with a lists
  fingerprint and the file families present), not one table per kind: thousands of rows, one parser
  registry, no migration per new kind. Per-kind column meaning is documented in `takeout/lists.py`.
- Lists never become observations or events, so rebuilds, near duplicates and every history figure
  are unchanged.
- `shown_list_items` (SQL view) is the one definition of "current" used by pages, rules and
  downloads: snapshot kinds from each account's newest export whose read contained that file family
  (an emptied list stays empty instead of falling back to an older export); comments, live chats and
  clips are the union of exports, newest row per ID.
- An archive whose history matches an import but whose lists are new becomes a list-only import of
  the same account, so a newer export taken while history was paused still brings its playlists.
  An archive with only `channel.csv` is still "no history" (AC1 unchanged).
- Imports made before lists existed are read from `sources/` by the `lists` job (Imports page
  button), not at startup.
- Download rules: "everything" now covers videos named by the lists and channels include
  subscriptions; `account` also matches list videos of that account; new predicates `playlist`,
  `list` (comments, live chats, clips, music library, uploads) and `subscribed`. The default details
  channel rule adds `subscribed`; saved selections keep their rules.

## Review
An independent design review (architecture-critic) found the original draft skipped new lists when
the history was unchanged, could not tell an emptied list from an absent one, and let pages and rules
disagree on "current". All three were fixed as above. Multi-part exports whose playlist video file
sits in another part than `playlists.csv` are not matched (none of the owner's archives is split).

## Verification
`powershell -NoProfile -File scripts/verify.ps1`: all checks passed (ruff, 71 tests including
`tests/test_extras.py` and the list rules in `tests/test_rules.py`, frontend lint, type check,
build). On a copy of the full library the backfill read 13 stored archives in 0.11 s; playlists 19
ms, a 1,269-video playlist page 24 ms, comments 28 ms, subscriptions 2 ms, "everything" selection 30
ms. The default details plan would fetch 1,332 list-only videos for 28 quota units. Pages were
checked in the browser on that copy (light at about 800 px, dark at 1024 px): no layout shift on
Comments, no horizontal scroll, all API calls 200.
