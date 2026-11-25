---
updated: 2026-11-26
branch: main
commit: see git log (manual downloads commit)
history: [2026-11-26-manual-downloads, 2026-11-26-m2-live-checks, 2026-11-26-image-archive, 2026-11-26-versioned-catalog]
plan: docs/PLAN.md
---

# Handoff

Current development state, written so a different person or coding agent can continue without the
previous conversation. Overwrite it at each handoff (git keeps earlier versions). Durable decisions
go to `docs/history/`, not here.

## Goal
Milestone M2 of [PLAN.md](PLAN.md): manual downloads with progress (done), then live API checks with
the owner's key (T12) and, when the owner says so, the full data set (T13).

## Constraints
- Requirements and criteria are in [SPEC.md](SPEC.md); design in [ARCHITECTURE.md](ARCHITECTURE.md).
- Personal archives in `input/` stay out of Git; tests use synthetic archives.
- Do not import the remaining archives (ds1, novalancs, ray, kisara2011) until the owner asks.
- Use the API key lightly: the subset needs about 100 units of the 10,000 daily.
- The project `.env` holds the owner's key; the agent's secret guard blocks reading it. The owner
  stores it with `uv run youtube-memoir api-key set --from-env-file .env`.

## State
- [verified] `scripts/verify.ps1` passes (ruff, pytest, frontend lint, type check, build).
- [verified] No scheduler: starting the app or importing creates no download job (AC16 test).
- [verified] Downloads page on `.library`: estimate updates with filters; real image downloads showed
  overall and per-step progress, rate, time left, current title, navigation percentage; Stop kept 28
  of 69 and starting again ran exactly the remaining 41 (AC17).
- [verified] Image rates: 2.3 s per video one at a time, 0.6-0.7 s with four in flight, no 429s.
- [unverified] Any YouTube Data API call with the real key; oEmbed codes for private and deleted
  videos; banner field; avatar URL changes over time.

## Done since last handoff
- Manual downloads (details and images) with saved filters, scope, plan, progress, stop and resume.
- `api-key` CLI command and Test key button; concurrent image fetching.

## In progress
- Nothing.

## Working tree
- Branch `main`; `.library/` is a local test library (git-ignored) with 178 archived videos' images.

## Next steps
1. After the owner stores the key: `uv run youtube-memoir --library .library api-key test`, then a
   details download on `.library` from the Downloads page ("Not downloaded yet", every watched video,
   channels of the selected videos). Record oEmbed codes (job result `oembed`), banner presence
   (`SELECT count(*), count(banner_url) FROM channel_current` in `catalog.sqlite`) and units in the
   M2 history record; tick T12 and AC-related open questions in SPEC.
2. T13 only on the owner's go-ahead.

## Blockers and open questions
- T12 needs the key stored by the owner (see Constraints).

## Relevant files and records
- Plan: [PLAN.md](PLAN.md). Specification: [SPEC.md](SPEC.md). Architecture: [ARCHITECTURE.md](ARCHITECTURE.md). Design: [DESIGN.md](DESIGN.md). History: [history/INDEX.md](history/INDEX.md).

## Run and verify
Commands are listed under Commands in [../AGENTS.md](../AGENTS.md); they are not repeated here.
Last verification run: `powershell -NoProfile -File scripts/verify.ps1`, all checks passed (2026-11-26).

## Gotchas
- The server loads code at start: restart it after backend changes.
- Only one process may open a library (lock file); stop the server before CLI imports. `api-key test`
  opens the library (for the quota ledger), so run it with the server stopped.
- Tests replace the key store with an in-memory one (`conftest.isolated_key`), so a stored key is
  never used by tests.
