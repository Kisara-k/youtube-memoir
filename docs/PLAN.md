---
status: active
updated: 2026-11-27
---

# Plan

The current implementation plan: milestones and the tasks of the current milestone. Requirements are
in [SPEC.md](SPEC.md) and design in [ARCHITECTURE.md](ARCHITECTURE.md). Detailed plans for a milestone
go in [plans/](plans/README.md); finished ones move to `plans/archive/`. Completed work is recorded in
[HANDOFF.md](HANDOFF.md) and `history/`, not kept here.

## Milestones
| Id | Goal | Covers | Status | Detailed plan |
|---|---|---|---|---|
| M1 | Import, deduplicate and explore history with insights; catalog, image archive and rules working against mocked YouTube services | R1-R18, AC1-AC15 | done | none (tasks below) |
| M2 | Manual downloads with progress; live verification with an API key: oEmbed codes, banner field, image rate limits (avatar URL changes moved to I1); full data set import and timing | R10-R13, R19, N2 | done | none (tasks below) |

| M3 | Other Takeout lists: playlists, subscriptions, comments, live chats, clips, music library, own channels and uploads; pages and downloads | R32-R37, AC35-AC38 | active | none (tasks below) |

Status: `planned`, `active`, `done`. Each milestone leaves the repository working and demonstrable.

## Milestone M3 (active)
Design: ARCHITECTURE "Takeout lists", decision D9. Sequential (one agent; backend and frontend share the API).
- [x] T14 `takeout/lists.py` parser, migration 4, writes on import, list-only archives, `lists` job for stored imports - needs: -; done when: AC35; verify: `uv run pytest tests/test_extras.py`
- [x] T15 `history/lists.py` queries and endpoints (playlists, playlist, subscriptions, comments, saved; video and channel pages for list-only IDs) - needs: T14; done when: AC36; verify: same
- [x] T16 Rules universe and predicates (`playlist`, `list_kind`, `subscribed`), rule editor, one-off playlist download - needs: T14; done when: AC37; verify: `uv run pytest tests/test_rules.py tests/test_downloads.py`
- [ ] T17 Frontend pages and navigation - needs: T15, T16; done when: AC38; verify: browser check on the full library (read the lists into it with the owner's archives; no downloads beyond one playlist)
- Checkpoint C4 after T16 (backend, tests green, commit); C5 after T17 (commit, handoff).

## Milestone M2 (done)
- [x] T9 Manual downloads: remove the scheduler and automatic jobs; saved selections (rules plus scope), plan, start, stop and resume; persisted progress - needs: -; done when: AC16 passes; verify: `uv run pytest tests/test_downloads.py tests/test_api.py`
- [x] T10 Downloads page with live progress, navigation percentage, one-off downloads from a video page; `api-key` CLI and Test key button - needs: T9; done when: AC17 passes; verify: browser check with a real image download
- [x] T11 Image rate check on the subset; four requests in flight (now 12 by default, D8) - needs: T9; verify: job results (see history record 2026-11-26-m2-live-checks)
- [x] T12 Details download on the subset with the owner's key: oEmbed codes, banner field, quota use; channel images at full size - needs: key in `.env`; verify: job results and catalog queries, recorded in the M2 history record
- [x] T13 Import all archives into the default library and time the full data set; fix what misses N2 - needs: the owner's go-ahead (given); verify: totals against independent counts, HTTP timings (history record 2026-11-26-full-dataset-performance). Heavy downloads stay with the owner; only one-video downloads were run.

## Later investigations (not scheduled)
- [ ] I1 Do channel picture URLs change when the picture changes? (profile pictures on yt3.ggpht.com, banners on yt3.googleusercontent.com) - needs: -; do not change code before the answer.
  Approach: first search the web for established behaviour (Google's image-serving URLs for channel art, developer reports, API documentation of `snippet.thumbnails` and `brandingSettings.image`). If it is established, check that the image archive's change detection matches it. If it is not, design for both cases: (a) a new URL for a new picture, where the old URL may keep serving the old picture or stop; (b) the same URL serving new content, detected by ETag or content hash on recheck. In both, a changed picture must become a new version and the earlier one stay viewable, an unchanged picture must not create a version, and a URL change alone with identical content must not count as a change. Optionally confirm later by rechecking the test library's archived channels weeks apart (scope "older than N days"). Record the outcome in `docs/history/` and the SPEC open question.

## Milestone M1 (done)
- [x] T1 Takeout reader (HTML conversion, JSON, normalization) - needs: -; done when: all archive formats read; verify: `uv run pytest tests/test_takeout_html.py`
- [x] T2 Library, schemas, import pipeline, events, near duplicates - needs: T1; done when: AC1, AC3-AC5 pass; verify: `uv run pytest tests/test_import.py tests/test_dedup.py tests/test_near_duplicates.py`
- [x] T3 Insights queries - needs: T2; done when: AC6, AC14 pass; verify: `uv run pytest tests/test_insights.py`
- [x] T4 Catalog (versions, API client, availability, refresh) - needs: T2; done when: AC7, AC8 pass; verify: `uv run pytest tests/test_catalog.py`
- [x] T5 Rules and image archive - needs: T2; done when: AC9, AC10 pass; verify: `uv run pytest tests/test_rules.py tests/test_thumbnails.py`
- [x] T6 Jobs, web API, CLI, backup - needs: T3-T5; done when: AC12, AC13 pass; verify: `uv run pytest tests/test_api.py tests/test_library.py`
- [x] T7 Web interface - needs: T6; done when: AC11, AC15 pass and the subset is explorable; verify: browser checks in light and dark themes. Verified: AC11 on a fixture library with changed title and images; AC15 every page in both themes, no overflow at 1024 px.
- [x] T8 Subset verification against the real archives - needs: T7; done when: totals match independent counts; verify: `uv run youtube-memoir --library .library import` on the subset and browser checks

## Checkpoints
- C1 after T2: imports and deduplication pass their tests. Commit.
- C2 after T6: backend complete with tests. Commit.
- C3 after T8: app usable on the subset. Commit and refresh [HANDOFF.md](HANDOFF.md).

## Parallel work and ownership
Sequential: one agent; backend and frontend share the HTTP API contract.

## Open questions
- See [SPEC.md](SPEC.md) open questions (oEmbed codes, banner field).
