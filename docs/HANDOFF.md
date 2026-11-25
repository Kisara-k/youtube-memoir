---
updated: 2026-11-26
branch: main
commit: see git log (API key in .env and M2 live checks)
history: [2026-11-26-api-key-in-dotenv, 2026-11-26-m2-live-checks, 2026-11-26-manual-downloads]
plan: docs/PLAN.md
---

# Handoff

Current development state, written so a different person or coding agent can continue without the
previous conversation. Overwrite it at each handoff (git keeps earlier versions). Durable decisions
go to `docs/history/`, not here.

## Goal
Milestone M2 of [PLAN.md](PLAN.md): only T13 is left (import the remaining archives and time the full
data set), which waits for the owner's go-ahead.

## Constraints
- Requirements and criteria are in [SPEC.md](SPEC.md); design in [ARCHITECTURE.md](ARCHITECTURE.md).
- Personal archives in `input/` stay out of Git; tests use synthetic archives.
- Do not import the remaining archives (ds1, novalancs, ray, kisara2011) until the owner asks.
- The API key is `YOUTUBE_DATA_API_V3_KEY` in the project's git-ignored `.env`, read by the app.
  Agents never read `.env` themselves; running the app that uses it is fine. Use quota lightly.

## State
- [verified] `scripts/verify.ps1` passes (ruff, 49 tests, frontend lint, type check, build).
- [verified] Key works (`api-key test`). Details for the subset: 3,401 videos and 1,445 channels, 99
  units, 47 s. oEmbed 403 = private, 404 = unavailable (checked against watch pages).
- [verified] Banner field still returned (1,272 of 1,445); banners now fetched at original size (`=s0`).
- [verified] Downloads page: estimate, live progress, Stop and resume, navigation percentage (AC17).
- [unverified] Whether picture URLs change when a picture changes (needs time); full data set timing.

## Done since last handoff
- API key moved from the Credential Manager to `.env` (keyring removed).
- M2 live checks; banner full size; planning figures calibrated.

## In progress
- Nothing.

## Working tree
- Branch `main`. `.library/` is the git-ignored test library: subset with details, 178 videos' and 26
  channels' images (25 channels also keep a 512x288 banner preview from before the `=s0` fix).

## Next steps
1. T13 when the owner asks: import the remaining archives into the default library, time imports and
   page queries against N2.

## Blockers and open questions
- None blocking. See SPEC open questions (picture URL changes).

## Relevant files and records
- Plan: [PLAN.md](PLAN.md). Specification: [SPEC.md](SPEC.md). Architecture: [ARCHITECTURE.md](ARCHITECTURE.md). Design: [DESIGN.md](DESIGN.md). History: [history/INDEX.md](history/INDEX.md).

## Run and verify
Commands are listed under Commands in [../AGENTS.md](../AGENTS.md); they are not repeated here.
Last verification run: `powershell -NoProfile -File scripts/verify.ps1`, all checks passed (2026-11-26).

## Gotchas
- The server loads code at start: restart it after backend changes.
- Only one process may open a library (lock file); stop the server before CLI imports. `api-key test`
  opens the library (for the quota ledger), so run it with the server stopped.
- Tests point the key file at a temporary path (`conftest.isolated_key`), so the real key is never used.
