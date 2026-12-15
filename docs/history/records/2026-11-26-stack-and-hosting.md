---
id: 2026-11-26-stack-and-hosting
title: Stack and hosting
date: 2026-11-26
kind: decision
summary: Local FastAPI + SQLite server with a React/Vite frontend on 127.0.0.1; nothing hosted
tags: [architecture, stack]
decided-by: owner
owner-words: "use recommendations, take the following changes:" (2026-11-25)
---

# Stack and hosting

## Context
Single user on Windows with complete watch and search history of several accounts (sensitive), about
75k events and 36k videos. History only arrives as Takeout files: the YouTube Data API has no watch
history and the Data Portability API is limited to EU/UK/CH consumers and needs Google verification.

## Decision
Python 3.13 FastAPI server bound to 127.0.0.1 with SQLite storage, serving a React + TypeScript SPA
built with Vite. Everything runs locally; no hosted component. Data lives in a library folder under
`%LOCALAPPDATA%\YouTube Memoir` (configurable, local disk only). The user chose this with the
designer during planning.

## Alternatives considered
- Python-only server-rendered pages (one toolchain): rejected because cross-filtering charts and
  tables across accounts and periods becomes clumsy.
- Streamlit: rejected for its rerun-everything model, limited layout control and testability.
- Desktop shell (Electron/Tauri): adds nothing over a local web app.
- Hosted service: adds authentication, TLS, patching and cost for data that only arrives as local
  files; off-site durability is achievable with backups instead.
- DuckDB instead of SQLite: faster analytics but an extra dependency and weaker for incremental
  upserts; SQLite is in the standard library and ample at this size.

## Evidence
- Verified: FastAPI 0.165.0 requires Python >= 3.11; Python 3.13.16 with SQLite 3.54.1 installed.
- Verified: YouTube Data API revision history states watch history is not accessible (2016, 2021).
- Verified: Data Portability API scopes are restricted and require verification and a security
  assessment; consumer sharing lists only EU, Switzerland and UK.
- Verified: SQLite docs: WAL does not work over network filesystems.

## Consequences
Two toolchains (uv and npm). Access from other devices and off-site backup are later additions.
