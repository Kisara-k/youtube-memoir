---
updated: 2026-12-24
branch: main
history: [2026-12-24-general-rules-not-screens, 2026-12-24-transparency-setting, 2026-12-24-animations-setting, 2026-12-24-styling-tokens-motion-dropdown, 2026-12-15-presets, 2026-12-15-ui-kit-controls, 2026-12-12-theme-direct-save, 2026-12-12-theme-kit-2, 2026-12-12-theme-kit-glass, 2026-12-01-takeout-lists, 2026-11-27-insight-navigation-and-feedback, 2026-11-27-same-zip-duplicate-review, 2026-11-26-full-dataset-performance]
plan: docs/PLAN.md
---

# Handoff

Current development state, written so a different person or coding agent can continue without the
previous conversation. Overwrite it at each handoff (git keeps earlier versions). Durable decisions
go to `docs/history/`, not here.

## Goal
Milestone M3 (other Takeout lists: playlists, subscriptions, comments, live chats, clips, music
library, uploads; pages, a combined view of several playlists, and downloads) is done. Open:
investigation I1 (do channel picture URLs change when the picture changes) and what the owner asks next.

## Constraints
- Requirements and criteria are in [SPEC.md](SPEC.md); design in [ARCHITECTURE.md](ARCHITECTURE.md).
- Personal archives in `input/` stay out of Git; tests use synthetic archives.
- Heavy downloads (details for all 36,053 videos, image archives) are the owner's to start.
- The API key is `YOUTUBE_DATA_API_V3_KEY` in the project's git-ignored `.env`, read by the app.
  Agents never read `.env` themselves; running the app that uses it is fine. Use quota lightly.

## State
- [verified] Styling tokens, motion, one custom dropdown, aligned Preferences (history 2026-12-24-styling-tokens-motion-dropdown).
  Browser-checked in Chromium, dark on the owner's library and light on `.library`: gliding highlights,
  dropdown by mouse, arrows, typing and Escape, stepper, switch, tooltips, toast, calendar popover.
  [not tested] Firefox and Safari, screen readers, how the motion feels (the test pane paints few frames).
- [verified] One focus line on every control, all twelve pages (same record, which has a before/now/why table).
- [verified] Animations setting (System, On, Off) and mirrored number field arrows (history 2026-12-24-animations-setting).
- [verified] The controls in the Appearance preview work (press, type, choose); nothing in it is saved.
- [verified] Transparency effects is System, On, Off below Animations (history 2026-12-24-transparency-setting).
- [verified] UI rules and parts are shared in `ui-kit`, none tied to one screen (history 2026-12-24-general-rules-not-screens).
- [open] The owner picks which tokens become settings (text size, density, focus line first).
- [verified] Themed controls pilot (history 2026-12-15-ui-kit-controls): `frontend/src/ui-kit/` holds the
  control classes, component tokens, `NumberField`, `Slider`, `Calendar`, toasts and tooltips; Settings has
  sliders for corner rounding and border strength (`web/controls.py`, `controls.toml`), switches for
  contrast, transparency and sync, color swatches, and Preferences that apply at once.
  Browser-checked on the owner's library, dark and light: themed dropdown list, calendar pick,
  stepper by click and arrow keys, a toast, round corners with subtle borders.
  [not tested] Firefox, keyboard use of the calendar, forced colors.
- [verified] Presets replace themes (history 2026-12-15-presets; `Libraries/theme-kit` 3.0.0, tag
  v3.0.0, vendored here). The app owns its settings; a preset is applied once or kept in sync.
  Browser-checked on the owner's settings, 2026-12-15: the 2.0 setup migrated with the same look
  (Glass Green applied, corner radius 4, no outline, shown as Changed); saving a preset, turning
  sync on, an edit to the preset file from outside reaching the open page within two seconds, a
  change in the app reaching the preset file, sync off, delete. The owner's settings were restored.
  [not tested] two apps synced to one preset at the same time (only this app uses the kit; covered
  by the library's tests), rename from the menu, light mode after this change, Firefox.
- [open] The owner reviews presets here before other apps adopt theme-kit 3. A preset editor is
  planned for Atlas; the library already has create, rename, update and delete.
- [verified] Corner rounding and Border strength both have Panels, Fields, Buttons rows with link
  toggles (Fields to Panels, Buttons to Fields), linked by default. Browser-checked 2026-12-15:
  tooltip, unlink, a separate button radius, relink.
- [open] Field and button corner rounding and border strengths (`controls.toml`) are not in presets.
- [open] Not done: per-setting reset.
- [open] The owner decides whether this moves into `Libraries/theme-kit` (the folder, plus
  `--t-control-radius`, `--t-field-border-color`, `--t-button-border-color` as settings, which
  would also put them in presets).
- [verified] `powershell -NoProfile -File scripts/verify.ps1` passes (ruff, 82 tests, frontend lint, type check, build), 2026-12-12.
- [verified] Appearance uses theme-kit 2 (history 2026-12-12-theme-kit-2). Browser-checked on `.library` with both theme folders redirected to a scratch folder:
  - migration from 1.0.0 rows
  - a hand edit reaching the open page within 1 s with no reload
  - each customization click saving at once (the preview path was removed afterwards; see history 2026-12-12-theme-direct-save)
  - save-as and more contrast (Sync was removed on 2026-12-15)
  - light and dark
  - the solid fallback from both the backend switch and the browser media query
- [verified] The owner's Windows "Transparency effects" is off (`EnableTransparency = 0`), so the real app shows solid surfaces while Transparency effects is on System. Glass was viewed only by injecting the glass block (debug).
- [unknown] The owner's default library has not been started with kit 2 yet. Its 1.0.0 appearance rows migrate on first start.
- [verified] M3 on a scratch copy of the full library: the lists job read 13 stored archives in
  0.11 s; list queries 2 to 30 ms. Browser: Playlists, a playlist, Comments, Subscriptions (all and
  never watched), Clips and more (clips, uploads), a list-only video page, a never-watched subscribed
  channel and the new rule conditions rendered, light at about 800 px and dark at 1024 px. No layout
  shift on Comments, no horizontal scroll, all API calls 200.
- [verified] AC38: combined playlist view (2,571 videos from 50 playlists, 151 in more than one),
  picker, "In more than one" and picking from the list, light at 1280 px and dark at 1024 px; an
  image download started from a 2-video playlist page archived exactly those 2 videos (scratch copy).
- [verified] The owner's default library: backup `backups/20261201-041220` taken, then
  `uv run youtube-memoir read-lists` read 13 stored archives; watch total unchanged (67,312), no
  import left unread. Saved download selections keep their rules; add "Subscribed channels" to the
  details channel rule to fetch subscriptions.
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
- M3: Takeout lists parsed (`takeout/lists.py`), stored per import read (migration 4,
  `shown_list_items`), backfilled by the `lists` job, shown on Playlists, Subscriptions, Comments and
  Clips and more pages, on video and channel pages, and selectable for downloads (`playlist`, `list`,
  `subscribed`). History record 2026-12-01-takeout-lists.
- Playlists opens on its Videos view (chosen playlists, tags, earliest added date, "In more than
  one"); the Playlists view selects rows for it. The `read-lists` CLI command.
- List tables (comments, clips, music library, uploads, playlist videos, subscriptions) follow the
  Videos table's column order and share its video cell (`components/VideoCell.tsx`).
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
1. Restart any running Memoir server so it serves the new build.
2. I1 when the owner asks (approach in PLAN.md).

## Blockers and open questions
- None.

## Relevant files and records
- Plan: [PLAN.md](PLAN.md). Specification: [SPEC.md](SPEC.md). Architecture: [ARCHITECTURE.md](ARCHITECTURE.md). Design: [DESIGN.md](DESIGN.md). History: [history/INDEX.md](history/INDEX.md).

## Run and verify
Commands are listed under Commands in [../AGENTS.md](../AGENTS.md); they are not repeated here.
Last verification run: `powershell -NoProfile -File scripts/verify.ps1`, all checks passed on the work in this commit (2026-12-01).

## Gotchas
- The server loads code at start: restart it after backend changes.
- Only one process may open a library (lock file); stop the server before CLI imports. `api-key test`
  opens the library (for the quota ledger), so run it with the server stopped.
- Do not run `ANALYZE` on the history database: with statistics the planner picks slower plans.
- Tests point the key file at a temporary path (`conftest.isolated_key`), so the real key is never used.
