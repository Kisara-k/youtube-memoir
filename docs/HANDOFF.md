---
updated: 2026-11-26
branch: main
commit: 0a349ae
history: [2026-11-26-stack-and-hosting, 2026-11-26-event-identity-and-deduplication, 2026-11-26-html-conversion, 2026-11-26-versioned-catalog, 2026-11-26-image-archive, 2026-11-26-takeout-repeated-events]
plan: docs/PLAN.md
---

# Handoff

Current development state, written so a different person or coding agent can continue without the
previous conversation. Overwrite it at each handoff (git keeps earlier versions). Durable decisions
go to `docs/history/`, not here.

## Goal
Milestone M1 of [PLAN.md](PLAN.md) is done. Next is M2: live checks with a YouTube Data API key and
the full data set.

## Constraints
- Requirements and criteria are in [SPEC.md](SPEC.md); design in [ARCHITECTURE.md](ARCHITECTURE.md).
- Personal archives in `input/` stay out of Git; tests use synthetic archives.

## State
- [verified] `scripts/verify.ps1`: ruff clean, 41 tests pass, frontend lint, type check and build pass.
- [verified] Subset (fs0 HTML, kisaradw JSON, kisarakdt HTML, kisarakd without history) imported into
  `.library/`: 4,347 watches, 1,200 searches, 3,491 videos, matching independent counts; re-import
  reported as duplicate; re-reading imports kept totals and superseded old readings.
- [verified] Real image archive for one video: 1280x720 WebP main and frame 1, 320x180 frames 2-3;
  second run confirmed all four with conditional requests.
- [verified] AC11 on a fixture library (mocked API and images): latest title with change marker,
  both title and thumbnail versions listed with dates. AC15: every page in both themes, no overflow
  at 1024 px.
- [verified] Full-scale synthetic timing: 25k-record import 0.92 s; slowest query (overview) 321 ms.
- [unverified] Live YouTube Data API calls (no key used); oEmbed codes for private/deleted videos;
  banner URL field; image request rate limits at scale.

## Done since last handoff
- Project initialized; backend, web interface, tests, subset verification.

## In progress
- Nothing.

## Working tree
- Branch `main`; `.library/` is a local test library (git-ignored).

## Next steps
1. M2: add an API key in Settings, refresh the subset, confirm oEmbed codes for private and deleted
   videos and whether the channel banner field still returns a URL.
2. Import the remaining archives (ds1, novalancs, ray, kisara2011) into the real library and time it.

## Blockers and open questions
- See SPEC open questions.

## Relevant files and records
- Plan: [PLAN.md](PLAN.md). Specification: [SPEC.md](SPEC.md). Architecture: [ARCHITECTURE.md](ARCHITECTURE.md). Design: [DESIGN.md](DESIGN.md). History: [history/INDEX.md](history/INDEX.md).

## Run and verify
Commands are listed under Commands in [../AGENTS.md](../AGENTS.md); they are not repeated here.
Last verification run: `powershell -NoProfile -File scripts/verify.ps1`, all checks passed (2026-11-26).

## Gotchas
- `uv run youtube-memoir serve` starts the scheduler, which archives images for the default rule
  (videos watched at least twice) without asking; use `--no-scheduler` for test libraries.
- The server loads code at start: restart it after backend changes.
- Only one process may open a library (lock file); stop the server before CLI imports.
