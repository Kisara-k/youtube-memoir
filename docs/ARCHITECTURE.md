# Architecture

How the system is, or is planned to be, built. States the current outcome only: reasoning and rejected
alternatives belong in [history/](history/README.md), required behavior in [SPEC.md](SPEC.md), upcoming
work in [PLAN.md](PLAN.md).

Status: implemented <!-- proposed | implemented | partly implemented; PLAN.md says which parts -->


## Context and scope
A single-user application on the user's Windows PC. Inside: importing Takeout archives, the activity
history, the video and channel detail archive, the image archive, insights and the web interface.
Outside: Google Takeout (the user downloads archives), the YouTube Data API v3 (`videos.list`,
`channels.list`, user's own key), YouTube oEmbed (availability evidence) and the YouTube image servers
(`i.ytimg.com`, channel image hosts). No hosted component.

## Overview
A Python 3.13 FastAPI server, started with one command, serves a React + TypeScript single-page app
(built with Vite) and a JSON API on `127.0.0.1`. All state is in a library folder of three SQLite
databases plus the original archives. Imports and downloads run on a background worker thread inside
the server, only when the user starts them. HTML history is first converted to Takeout JSON records, so the rest of the pipeline handles
one record format.

## Components
| Component | Responsibility (what it owns, and what it does not) | Location |
|---|---|---|
| Library | Resolves the library folder and file paths, opens SQLite connections (WAL, one writer lock per file), runs schema migrations. No domain logic. | `src/youtube_memoir/library.py`, `db.py`, `schema.py` |
| Takeout reader | Opens a zip or folder, finds history files and the channel file, converts HTML to Takeout JSON records, parses JSON. Pure: no database access. | `src/youtube_memoir/takeout/` |
| History | Owns `history.sqlite`: accounts, imports, parse runs, observations, canonical events, near-duplicate pairing and merge decisions, pins, settings, jobs. Builds events. | `src/youtube_memoir/history/` |
| Insights | Read-only queries over history (and attached catalog) for the overview, tables and detail pages. | `src/youtube_memoir/history/insights.py` |
| Catalog | Owns `catalog.sqlite`: versioned video and channel details, availability, quota ledger. Talks to the YouTube Data API and oEmbed. | `src/youtube_memoir/catalog/` |
| Media | Owns `thumbnails.sqlite`: image blobs and image versions; fetches, revalidates and serves images. | `src/youtube_memoir/media/` |
| Rules | Parses and validates rule trees and compiles them to SQL over history. | `src/youtube_memoir/rules.py` |
| Downloads | Saved selections (rules plus scope) for details and images; plans (due counts, quota, size, time) and runs them with progress. Nothing starts on its own. | `src/youtube_memoir/downloads.py` |
| Jobs | Single background worker with a job queue, persisted progress (phases, counters, current item) and cancellation; no scheduler. | `src/youtube_memoir/jobs.py`, `src/youtube_memoir/progress.py` |
| API key | `YOUTUBE_DATA_API_V3_KEY` in the project's git-ignored `.env`, read on each use; `MEMOIR_YOUTUBE_API_KEY` in the environment overrides. Never returned or logged. | `src/youtube_memoir/apikey.py` |
| Web API | FastAPI routes, request validation, serving the built frontend. No SQL. | `src/youtube_memoir/web/` |
| Frontend | Pages, charts and tables; calls the Web API only. | `frontend/` |
| CLI | `youtube-memoir serve`, `import`, `rebuild`, `read-lists`, `backup`, `export-images`, `api-key set|status|test|clear`. | `src/youtube_memoir/cli.py` |

## Dependencies
- `web -> (history, insights, catalog, media, downloads, jobs, apikey) -> library -> db`
- `jobs -> downloads -> (rules, catalog, media, progress)`; `history -> takeout`; `catalog -> library`;
  `media -> library`.
- External network only through `catalog/youtube.py`, `catalog/oembed.py` and `media/fetch.py`, all
  using one shared `httpx` client factory so tests inject a mock transport.
- The frontend depends only on the HTTP API.

## Interfaces
| Interface | Provider | Consumers | Contract (where defined) | Stability |
|---|---|---|---|---|
| Takeout record | Takeout reader | History | `takeout/records.py` `TakeoutRecord` (Takeout JSON fields: header, title, titleUrl, subtitles, description, details, time, products, activityControls) | stable |
| HTTP API | Web API | Frontend | `web/routes_*.py`, typed in `frontend/src/api/types.ts` | draft |
| Download selection and progress | Downloads, Jobs | Web API, Frontend | Selection `{videos, channels, scope, days}` in `downloads.py`; progress snapshot `{phases, counts, current, note}` in `progress.py` | draft |
| Rule tree | Rules | Downloads | JSON: `{"op":"any"|"all","items":[...]}`, `{"op":"not","item":...}`, predicates `{"type": ..., ...}`; `rules.py` | draft |
| Version store | Catalog | Catalog, Insights | `catalog/versions.py` `record(entity, id, group, payload, observed_at, source)` | stable |

## Data and state
Library folder, default `%LOCALAPPDATA%\YouTube Memoir` (from `platformdirs`), override with
`MEMOIR_LIBRARY` or `--library`. Must be on a local disk (no sync or network folder: SQLite WAL needs one host).

```
history.sqlite     accounts, imports, parse_runs, coverage, observations, events, near_pairs,
                   merge_decisions, pins, settings, archive_rules, jobs
catalog.sqlite     entities (video/channel), versions, quota
thumbnails.sqlite  blobs (by SHA-256), image_versions, image_slots, view image_files
sources/<sha256>.zip   original archives as imported (folders are zipped on import)
backups/<timestamp>/   VACUUM INTO snapshots (thumbnails optional)
```

**Imports.** An import is fingerprinted by the SHA-256 of its history files' contents (kind and file
hash), so the same history imported as a zip or a folder, or twice, is recognised and skipped. The
archive is read and converted outside any transaction; the original is copied to `sources/` (temporary
file, then rename) and the import, its parse run and observations are written in one transaction.
At most one history file per kind is read per import (JSON preferred), so multiplicity is counted per
history file. The export date is taken from the archive name (`takeout-YYYYMMDDTHHMMSSZ`), otherwise
the latest record time. Without a channel file, the account is suggested from event overlap with
existing accounts, and a high overlap is reported before a new account is created.

**Takeout lists (R32).** `takeout/lists.py` parses the archive's other CSVs into `ListItem`s (pure;
one kind per file family: `playlist`, `playlist_video`, `subscription`, `comment`, `live_chat`,
`clip`, `music`, `channel`, `upload`). Playlist video files are named after the playlist title
(`<title>-videos.csv`, `(n)` before `.csv` for case-only twins); they are matched to `playlists.csv`
rows by exact title first, then case-insensitively in file order. Comment and chat text is
Takeout's comma-joined JSON segments, stored as a JSON array; a playlist file with no matching row
is kept as a playlist known by its file (`file:` ID). Rows go to `list_reads` (one per import and
read, with `LISTS_VERSION`, a lists fingerprint and the file families present) and
`list_items(read_id, kind, item_id, parent_id, position, time_s, video_id, channel_id, title, text,
data)`. They never become observations or events, so rebuilds and history figures are untouched.
Reads are written in the import transaction; imports with no read at the current version are read
from `sources/` by the `lists` job (Imports page; an unreadable source is recorded as an empty read
with its error). An import is a duplicate only when both its history and lists fingerprints are
known: the same history with new lists becomes a list-only import of that account (no parse run,
fingerprint `lists:<hash>`), and so does an archive with lists but no history (`channel.csv` alone
does not count). The view `shown_list_items` is the one definition used by pages
(`history/lists.py`), rules and downloads: per account, snapshot kinds come from the newest export
(by `export_time`, all its parts) whose read had that file family, so an emptied list stays empty;
comments, live chats and clips are the union of exports, newest row per ID. Rules and downloads take
their video universe from watched videos plus the videos the shown lists name, and their channel
universe adds subscriptions. Video and channel pages exist for any such ID. Known limit: a playlist
video file in another part of a split export than `playlists.csv` is not matched.

**Parse runs.** Observations belong to a parse run (`parser_version`). An import can be re-read from
`sources/` under a newer parser; the new run becomes the import's active run and the earlier run's
observations stay stored but are superseded. Events use active runs only.

**Observations and events.** Every record of the active run is an observation with its normalized
fields and the raw record. Events are derived per account: identity is `(account, kind, item_key,
time_s)` where `item_key` is the video ID for watches, the query for searches and the URL or text
otherwise, and `time_s` is the UTC time truncated to the second (HTML has seconds, JSON milliseconds;
HTML truncates). A watch without a video ID takes the ID of the single ID-bearing watch of the same
account at the same second in another import, if there is exactly one. Multiplicity is the maximum
count of an identity within any single history file of any import (Takeout repeats some events,
such as ads, in both the watch and the search file of one export). Events carry the best-known time (milliseconds when any
source had them), title and channel from the newest export that has them, platform (YouTube Music if
any source says so), ad flag (any source), the set of imports that contain them, and local-time fields
(day, hour, weekday) in the display time zone. Events are rebuilt for an account after an import, an
account change or a merge decision (deterministic from active observations plus decisions); a time zone
change only recomputes the local-time fields.

**Music is read per video.** Insight queries classify a watch by its video: a video with any
non-merged watch on YouTube Music (any account, any time) is a music video (`insights.MUSIC_VIDEOS`,
an uncorrelated subquery along the covering `events_kind_video` index), so the platform filter, the
music share and the Music mark count every watch of it. Searches, and watches without a video, keep
their own platform. Nothing stored changes: the video page still lists each view's platform. Full data
set, 2026-11-26: overview 136 ms (music) and 174 ms (YouTube) against 78 ms unfiltered.

**Display preferences.** Account order and colors are library settings (`account_order`,
`account_colors` in the settings table), so they follow the library and its backups. Color values
accept a numeric palette slot or a validated `#rrggbb` seed. Appearance is not a library setting:
`web/theme.py` wires the vendored theme-kit 3 (`web/theme_kit/`) to `/api/theme` (state; PUT
changes settings), `/api/theme/preset` (apply a preset, or none), `/api/theme/sync`,
`/api/theme/presets` (save the current look; PATCH renames, DELETE deletes), `/api/theme/reveal`,
`/api/theme.css` (ETag, no-cache) and `/api/theme/events` (SSE version stream from a `watchfiles`
watcher). Files: this app's own settings in `%APPDATA%\youtube-memoir\appearance.toml`
(`MEMOIR_CONFIG_DIR`); presets in `%APPDATA%\Agentic\presets\` (`AGENTIC_PRESETS_DIR`). The app's
look comes from its own file; only while it syncs with a preset do the preset's settings win, and
then the watcher also copies them into the app's file. No process runs between apps: the preset file
is the shared state. At start `migrate_v2` turns a theme-kit 2 setup (theme, overrides, a followed
shared appearance) into own settings and presets (history 2026-12-15-presets). `index.html`
links the stylesheet render-blocking and sets `data-theme` from its `--t-mode` before first paint;
`lib/appearance.ts` keeps Settings state and saves each change at once. The saved color swatches live in the
appearance file too. Leftover 1.0.0 `appearance_*` settings rows are deleted at start. An
empty account selection is sent as `accounts=none` and matches nothing. Table column order is per
browser too (`memoir-columns-<table>`, `lib/columns.ts`).

`AccountsCard` is shared by Overview and Settings. It joins filtered activity by account ID onto the
full library order. dnd-kit 6/10 handles in-place vertical sorting with pointer and keyboard sensors.
Account changes use the existing settings endpoint and optimistically update the shared settings
query, with one account write in flight and field-level rollback. The account card applies a pending
order in the drag-end render so the drag preview and saved row order meet without an intervening
frame. The response reconciles the settings cache without a second fetch after success. A failure
restores the previous values. The swatch picker uses native popover dismissal and focus recovery.
Accent, surface and account pickers share a `react-colorful` 5.7 editor. Save applies the draft to the
active role. Add color stores the draft in the saved palette (the appearance file), and the saved swatch's context menu
can remove it independently of active colors. The sidebar mark uses the derived accent tokens.

**URL state.** Filters, sort and search live in the URL. The sidebar remembers each visited view's
query while the shell is mounted. A first visit to an insights view inherits the active shared filters.
Period controls complete partial year or month input to a range boundary and use a native calendar
for date picking. The video query applies the minimum watch count to the filtered aggregates before
counting and paginating. Existing `page` links set the first result page. Each user action changes the URL with one
`setSearchParams` call: react-router 7 hands a functional update the params of the last render, so a
second call in the same event overwrites the first (`useSort` sets `sort` and `dir` together). The
video table sorts by name on the shown title (catalog title, else the newest Takeout title), 81 ms on
the full data set.

**Library browsing.** `LibraryTable` uses `useColumnLayout` for Videos, Channels, Search terms,
and Search activity. A shared infinite query and `ScrollMore` observer drive those tables and the
Overview ranked lists. The library observer uses the document viewport. Ranked lists supply their
own scroll roots. Scroll tails retry explicitly after a failed next-page request. Search events
sort by timestamp with event ID as the unique tie-breaker. Column widths are independent of row
contents and stay per view in the browser. Persisted widths are fitted to the table's measured
width, and an interior resize transfers space between adjacent columns. Video detail previews use
the current `frame1`, `frame2` and `frame3` images from the archive or the numbered YouTube stills.
Verify the scrolling and layout interactions against a synthetic multi-page library in Edge.

**Near duplicates.** Rebuild order: (1) stored decisions are matched to current events by natural
identity (account, kind, item, both `time_s`); a decision whose two events now share an archive SHA-256, or that
no longer finds both events, is kept but flagged stale and not applied; applied `merge` and `keep`
decisions remove their events from the pool. (2) Remaining candidates: same account, kind and item,
multiplicity 1, no archive SHA-256 in common, and each event's time inside the covered period (per import and
kind) of at least one import containing the other. (3) Candidates are sorted by (distance, earlier
time, later time) and matched greedily one-to-one. Up to 10 min: merged automatically; over 10 min up
to 2 h: pending review (defaults; both are settings). The surviving event is the one with millisecond precision, otherwise the one
from the newest export. Merged events stay stored with `merged_into` set and are excluded from
insights. Known limitation: an identity with multiplicity above 1 is never paired.

**Versioned details (catalog).** One append-mostly `versions` table, insert-on-change with a hash of
the canonical JSON payload (Kimball type 2 / Data Vault satellite with hashdiff). Fields are split into
groups by rate of change, each with an explicit field list, so a change in one does not copy the
others: video `title`, `description`, `core` (channel, publish date, duration, category, tags,
language, definition, caption, licensed content, live state, topics), `status` (privacy, upload
status, embeddable, license, made for kids), `stats` (views, likes, comments, concurrent viewers),
`thumbs` (thumbnail URLs), `extra` (any remaining fields, so new API fields cause one version at most),
`availability`; channel `name`, `description`, `core`, `images`, `stats`, `extra`, `availability`.
Only API fetches write versions, always observed "now": equal hash to the latest version extends its
`last_confirmed`, otherwise a new version is appended. The current version is the latest by
`first_seen`. Titles and channel names seen in Takeout exports are read from observations (dated by
export) and merged into the displayed history; they are not written to the catalog, so imports touch
only `history.sqlite`.

**Images.** `blobs` stores each distinct image once by SHA-256. `image_slots` holds, per owner and slot
(`main`, `frame1`, `frame2`, `frame3`, `avatar`, `banner`), the current URL, ETag and state.
`image_versions` records each distinct image with variant, size, format, first seen and last confirmed.
Chains: main and frame 1 `maxres*`, `sd*`, `hq*`, `mq*`, default; frames 2 and 3 `mq*`, default; WebP
then JPEG for each. A 404 response is never stored. Revalidation sends `If-None-Match`: 304 confirms,
200 with a new hash adds a version, 404 marks the slot gone and keeps its versions.
The `image_files` view exposes readable paths for browsing with any SQLite tool.

**Downloads.** Details (API) and images are downloaded only when the user starts them. Each kind has
one saved selection in `archive_rules` (target `details` or `images`):
`{"videos": rule, "channels": rule, "scope": "new"|"stale"|"all"|"unavailable", "days": N, "workers": N}`.
`workers` is how many API batches or image owners run at once (`parallel.py`; defaults 8 and 12);
results are handled on the job thread, each item's writes are one short transaction, and the API
client retries rate limits with back-off while charging the quota ledger per attempt. Rules are
compiled to a parameterised `SELECT id` over history ("everything" and "nothing" are predicates;
"channels of the selected videos" takes both the Takeout channel and the API channel). The scope picks
due items: never downloaded, never or older than N days, all, or (details) unavailable ones; due items
run oldest first, so a stopped download continues where it left off. Details select channels after the
video step, so channels learned from the API are included. A plan endpoint reports selected and due
counts, quota units, new storage and an estimated time before starting. One download per kind may be
queued or running. Progress is a JSON snapshot on the job row (phases with done and total, counters,
current item), written at most every 0.4 s and polled by the interface every second while active.

## Cross-cutting concerns
- Errors: import errors name file and record; jobs record failures per item and continue; on
  `quotaExceeded` a job stops, reports it and frees the worker. Downloads select items by their last
  download time, so a stopped download resumes where it left off when started again.
- Logging: standard `logging` to the console. The API key is sent in the `X-goog-api-key` header,
  never in a URL, so it cannot appear in logs or error messages.
- Configuration: library path from flag or environment; everything else in the `settings` table.
- Security: loopback binding only; `TrustedHostMiddleware` (127.0.0.1, localhost); every
  state-changing request must carry the `X-Memoir` header, which cross-site pages cannot send without
  a CORS preflight that the server refuses; key in the git-ignored `.env`; uploads written only inside
  the library. These stop web pages, not other programs on the PC (no per-launch token).
- Concurrency: one uvicorn worker. One writer per database file (a lock per file, `BEGIN IMMEDIATE`,
  `busy_timeout`); readers use their own connections in WAL mode. Network calls never run inside a
  transaction: catalog and media jobs commit per batch, so interrupted jobs resume cleanly. A library
  lock file allows one process (server or CLI) to write the library at a time. Jobs left `running` at
  startup are marked failed.

## Quality strategy
- N2: covering indexes per grouping (kind with video, channel, local day or lower-cased search term,
  then filter and value columns); insights are grouped scans along them (no `count(DISTINCT)` over
  all events, no summary tables); no `ANALYZE` statistics (they made plans worse); text filters use
  a sequential scan. The overview endpoint returns totals and per-account figures; pages load top
  lists from the table endpoints in parallel. Measured on the full data set (history record
  2026-11-26-full-dataset-performance).
- N3: no delete statements for observations, versions or image versions; tests assert row counts never
  drop across refreshes.
- Tests (pytest): synthetic Takeout fixtures built in code (no personal data in the repository);
  network mocked with `httpx.MockTransport`; FastAPI `TestClient` for routes. The real archives in
  `input/` (git-ignored) are used for local verification only.
- Frontend: TypeScript type check, oxlint, production build; browser checks of each page.

## Runtime and deployment
`uv run youtube-memoir serve` builds nothing; it serves `frontend/dist` when present. Development runs
Vite on port 5173 with `/api` proxied to the server on 8765. No packaging beyond the repository.

## Significant design decisions
| Id | Decision | Status | History record |
|---|---|---|---|
| D1 | Local FastAPI + SQLite server with React/Vite frontend; nothing hosted; Tauri and a Rust backend reviewed, not adopted | accepted | 2026-11-26-stack-and-hosting, 2026-11-26-desktop-shell-and-rust-reviewed |
| D2 | Observations plus derived events; multiplicity = max per import; union of exports; near-duplicate pairing with review | accepted | 2026-11-26-event-identity-and-deduplication |
| D3 | HTML converted to Takeout JSON records first, accepting all activity types | accepted | 2026-11-26-html-conversion |
| D4 | Insert-on-change versioned details split by rate of change; never delete; 30-day default recheck age | accepted | 2026-11-26-versioned-catalog |
| D5 | Rule-selected image archive in thumbnails.sqlite; YouTube hotlinks otherwise | accepted | 2026-11-26-image-archive |
| D6 | Details and images download only when started by hand, on saved filters, with live progress; no scheduler | accepted | 2026-11-26-manual-downloads |
| D7 | API key in the project's git-ignored `.env`, read by the app; not the Windows Credential Manager | accepted | 2026-11-26-api-key-in-dotenv |
| D8 | Downloads run several requests at once (details 8, images 12 by default), set per download | accepted | 2026-11-26-download-concurrency |
| D9 | Other Takeout lists stored per import read in one generic `list_items` table, never as events; snapshot kinds shown from each account's newest export | accepted | 2026-12-01-takeout-lists |

## Risks and open questions
- oEmbed cannot tell deleted from terminated videos (both 404); 403 means private.
- The banner URL field is deprecated; it still works (full size with `=s0`) but may stop.
- YouTube may throttle bulk requests; downloads back off and retry, and resume when started again.
- Whether channel picture URLs change with the picture is open (PLAN I1).
- Takeout formats change without notice; the reader fails loudly with record numbers.
