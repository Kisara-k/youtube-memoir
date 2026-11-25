---
updated: 2026-11-26
branch: main
commit: none
history: [2026-11-26-stack-and-hosting, 2026-11-26-event-identity-and-deduplication, 2026-11-26-html-conversion, 2026-11-26-versioned-catalog, 2026-11-26-image-archive]
plan: docs/PLAN.md
---

# Handoff

Current development state, written so a different person or coding agent can continue without the
previous conversation. Overwrite it at each handoff (git keeps earlier versions). Durable decisions
go to `docs/history/`, not here.

## Goal
Deliver milestone M1 of [PLAN.md](PLAN.md): import, deduplicate and explore history; catalog, image
archive and rules working against mocked YouTube services.

## Constraints
- Requirements and criteria are in [SPEC.md](SPEC.md); design in [ARCHITECTURE.md](ARCHITECTURE.md).
- Personal archives in `input/` stay out of Git; tests use synthetic archives.

## State
- [verified] Backend and frontend implemented; backend tests pass (`uv run pytest`).
- [unverified] Subset verification against the real archives in progress.

## Done since last handoff
- Project initialized; backend, tests and web interface written.

## In progress
- T8 subset verification.

## Working tree
- Branch `main`, no commits yet.

## Next steps
1. Verify the app on a subset of the real archives and in both themes.
2. Commit, then run M2 live checks with an API key.

## Blockers and open questions
- See SPEC open questions.

## Relevant files and records
- Plan: [PLAN.md](PLAN.md). Specification: [SPEC.md](SPEC.md). Architecture: [ARCHITECTURE.md](ARCHITECTURE.md). History: [history/INDEX.md](history/INDEX.md).

## Run and verify
Commands are listed under Commands in [../AGENTS.md](../AGENTS.md); they are not repeated here.
Last verification run: `uv run pytest` 39 passed (2026-11-26).

## Gotchas
- None yet.
