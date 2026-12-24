# youtube-memoir

Local app merging YouTube Takeout history from several accounts into an archive with insights. FastAPI + SQLite backend (`src/youtube_memoir/`), React + Vite frontend (`frontend/`).

## Commands
From the repository root.
- Install: `uv sync` and `npm --prefix frontend ci`
- Run: `npm --prefix frontend run build`, then `uv run youtube-memoir serve` (127.0.0.1:8765; `--library <dir>` for a test library). Nothing downloads unless started on the Downloads page.
- API key: the app reads it from `.env`; check with `uv run youtube-memoir api-key status|test` (never read `.env` yourself)
- Lint: `uv run ruff check .` and `npm --prefix frontend run lint`
- Test: `uv run pytest`
- Verify: `powershell -NoProfile -File scripts/verify.ps1`

## Rules
- Requirements only in `docs/SPEC.md`, design only in `docs/ARCHITECTURE.md`; link, don't restate.
- Meaningful change: follow `docs/DEVELOPMENT.md`. Over 3 substantive files: plan first.
- UI feedback about one screen is a general rule: change it once in `Libraries/theme-kit` (`web/ui`), for every screen and app; never edit the copy here.
- Done means the check ran; report command and result.
- Commit locally without asking. With a remote, push finished, verified work (ordinary pushes only); force, delete or mirror pushes need approval.
- Record decisions in `docs/history/`; update `docs/HANDOFF.md` before stopping.
- `input/` holds personal Takeout archives: never commit or copy them into tests or docs; tests build synthetic archives.

## Read on demand
- `docs/README.md` maps every document.
