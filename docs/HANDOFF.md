---
updated: 2026-11-27
branch: main
commit: 'HEAD^{/^Refine insight navigation and visual feedback}'
history: [2026-11-27-insight-navigation-and-feedback, 2026-11-27-same-zip-duplicate-review, 2026-11-26-continuous-library-pages, 2026-11-26-full-dataset-performance]
plan: docs/PLAN.md
---

# Handoff

Current development state, written so a different person or coding agent can continue without the
previous conversation. Overwrite it at each handoff (git keeps earlier versions). Durable decisions
go to `docs/history/`, not here.

## Goal
Milestones M1 and M2 of [PLAN.md](PLAN.md) are done. Open: investigation I1 (do channel picture URLs
change when the picture changes) and whatever the owner asks next.

## Constraints
- Requirements and criteria are in [SPEC.md](SPEC.md); design in [ARCHITECTURE.md](ARCHITECTURE.md).
- Personal archives in `input/` stay out of Git; tests use synthetic archives.
- Heavy downloads (details for all 36,053 videos, image archives) are the owner's to start.
- The API key is `YOUTUBE_DATA_API_V3_KEY` in the project's git-ignored `.env`, read by the app.
  Agents never read `.env` themselves; running the app that uses it is fine. Use quota lightly.

## State
- [verified] `pwsh -NoProfile -File scripts/verify.ps1` passes (ruff, 58 tests, frontend lint, type check, build).
- [verified] Edge with synthetic data restored sidebar search and sort, expanded dates, applied the minimum watch count, and showed the account-colored tooltip beside the last bar.
- [verified] Edge at 1024 and 1600 px measured the 8 px ranked scrollbar inset, with a 13 px row-to-edge clearance. A delayed account drop kept opacity at 1 and issued no settings read after success. Save errors roll back.
- [verified] Edge exercised Save, Add color, and context-menu Delete by pointer and keyboard. The sidebar logo followed preset and custom accents.
- [verified] AC32 and AC33 (formerly the first AC22 and AC23) passed in Edge with a synthetic library. See the [custom colors record](history/records/2026-11-26-custom-appearance-colors.md) for browser checks.
- [verified] AC25 passed in Edge with the synthetic multi-page library. See the [shared tables record](history/records/2026-11-26-library-tables-and-compact-controls.md).
- [verified] Account drops display the new order in the first frame, with rollback on save error. See the [drop timing record](history/records/2026-11-26-account-drop-order.md).
- [verified] AC26 passed in Edge with synthetic data. See the [document scrolling record](history/records/2026-11-26-continuous-library-pages.md).
- [verified] Edge at 1024 and 1600 px applied preset and custom accents to the scroll thumbs on the document and ranked lists, with a 5 px transparent track.
- [verified] AC18 to AC21 (music per video, account toggles, preferences, stable layout): tests,
  browser checks on the test library (port 8766), music query timings on the full library (read-only).
- [unverified] The changes were exercised on a synthetic library; the owner's library was left untouched.
- [verified] Default library (`%LOCALAPPDATA%\YouTube Memoir`) holds all eight archives plus six
  legacy July 2025 exports (history record 2026-11-26-legacy-history-import): 67,420 watches, 16,289
  searches, 10 accounts with history; 108 near-duplicate pairs from the legacy imports await review.
- [verified] Full data set over HTTP: overview 144 ms, video table 129 ms, video page 41 ms.
- [verified] Downloads on the full library: plans for everything (details 950 units, about 8 min;
  images about 5.3 GB, about 9 h) and one-video details and image downloads work.
- [unverified] I1: picture URL behaviour when a channel changes its picture.

## Done since last handoff
- Insight state survives view switching. Date fields complete partial dates by boundary and Videos has a minimum watch filter.
- Duplicate review on rebuild matches sources by ZIP content hash even if the import records differ.
- Music is read per video in every insight display (R20); account chips toggle over a full selection,
  `accounts=none` for an empty one (R21); account order and colors in Settings (library settings),
  theme mode, accent presets and surface tones (browser) (R22); fixed-size components keep their size
  while loading, Overview lists scroll inside their cards and load more (N7, was R23). History record
  2026-11-26-music-per-video-and-display-preferences.
- Table sorting fixed on Videos, Channels and Searches (sort and direction now one URL update); video
  table sorts by title and moves columns (drag or Alt+arrows, Reset columns); marks inline so rows
  are even (AC21 to AC23). SPEC additions reviewed by kind. History record 2026-11-26-sort-lost-in-url-update.
- Video table columns resize (drag a header's right edge or Alt+Shift+arrows; Reset columns clears
  widths too) (R25, AC24, browser check on port 8766). History record 2026-11-26-resizable-columns.

## In progress
- Nothing.

## Working tree
- Branch `main`. `.library/` is the git-ignored test library (subset, with details and some images).
  The default library has one video's details and images from the validation run.

## Next steps
1. Restart any running Memoir server and reload the tab. Use Settings > Rebuild history to recompute
   existing duplicate-review results with the ZIP source rule.
2. I1 when the owner asks (approach in PLAN.md).

## Blockers and open questions
- None.

## Relevant files and records
- Plan: [PLAN.md](PLAN.md). Specification: [SPEC.md](SPEC.md). Architecture: [ARCHITECTURE.md](ARCHITECTURE.md). Design: [DESIGN.md](DESIGN.md). History: [history/INDEX.md](history/INDEX.md).

## Run and verify
Commands are listed under Commands in [../AGENTS.md](../AGENTS.md); they are not repeated here.
Last verification run: `pwsh -NoProfile -File scripts/verify.ps1`, all checks passed on the work in this commit (2026-11-27).

## Gotchas
- The server loads code at start: restart it after backend changes.
- Only one process may open a library (lock file); stop the server before CLI imports. `api-key test`
  opens the library (for the quota ledger), so run it with the server stopped.
- Do not run `ANALYZE` on the history database: with statistics the planner picks slower plans.
- Tests point the key file at a temporary path (`conftest.isolated_key`), so the real key is never used.
