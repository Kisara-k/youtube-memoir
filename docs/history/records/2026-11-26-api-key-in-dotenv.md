---
id: 2026-11-26-api-key-in-dotenv
title: API key in the project's .env file, not the Credential Manager
date: 2026-11-26
kind: decision
summary: The app reads YOUTUBE_DATA_API_V3_KEY from the git-ignored .env; the Windows Credential Manager and keyring are dropped
tags: [security, catalog]
decided-by: owner
owner-words: "It is actually preferable at this stage to have the key in plain text inside the project, and not have in the credential manager where other Windows applications may potentially access it." (2026-11-25)
---

# API key in the project's .env file, not the Credential Manager

## Context
M1 stored the YouTube Data API key in the Windows Credential Manager through `keyring`, so it was
never plain text on disk. The owner keeps the key in a `.env` file in the project folder and prefers
that: Credential Manager entries can be read by any application running as the same Windows user,
while the key file stays inside the project.

## Decision
- The app reads `YOUTUBE_DATA_API_V3_KEY` from `<project>/.env` on each use; the environment variable
  `MEMOIR_YOUTUBE_API_KEY` overrides it. `keyring` is removed.
- Settings (Save key, Remove key) and `youtube-memoir api-key set|clear` edit only that one line of
  `.env`, keeping every other line.
- The key is still never returned by the server, logged or committed (`.env` is git-ignored).

## Alternatives considered
- Keep the Credential Manager: rejected by the owner (readable by other applications of the user).
- Both, file first: two places to keep in sync for one key.

## Consequences
- The key is plain text in the project folder: copies and backups of the folder carry it.
- The app finds `.env` relative to its source tree, so it assumes it runs from this repository.
- Coding agents still never read `.env` themselves; the app consuming it for tests is acceptable.
