---
id: 2026-11-26-desktop-shell-and-rust-reviewed
title: Tauri shell and Rust backend reviewed, not adopted
date: 2026-11-26
kind: decision
summary: The local server in a browser stays; Tauri would mainly remove the open port, and a Rust backend would not speed up the parts that take time
tags: [architecture, stack, performance, security]
decided-by: agent
related: [2026-11-26-stack-and-hosting, 2026-11-26-full-dataset-performance, 2026-11-26-download-concurrency]
---

# Tauri shell and Rust backend reviewed, not adopted

## Context
After M2 the owner asked whether a Tauri desktop app, or a backend rewritten in Rust, would be better
for an app that keeps everything local. The agent recommended keeping the browser setup; the owner
replied "Okay, briefly mention these findings and decisions in the relevant documentation" (2026-11-26).

## Decision
Keep the FastAPI server on `127.0.0.1` opened in the browser (D1). Revisit only for a concrete need:
an installed app with its own window, or a measured bottleneck that profiling attributes to Python.

## Alternatives considered
- Tauri: a native window, an installer and no open TCP port (requests go over in-process IPC). Its
  backend is Rust, so it means a rewrite or a frozen Python sidecar, which brings back local IPC
  plus packaging and antivirus friction. The frontend would carry over unchanged.
- Rust backend: SQLite does the query work in either language, and downloads wait on the network.
  Gains would be limited to import parsing, response serialisation, start-up and memory.
- Cheaper steps if wanted later: pywebview for a native window around the same server; a per-launch
  token on every request; orjson or a small Rust extension for import parsing only.

## Evidence
- Verified (earlier records): overview 144 ms over HTTP with about 50 ms in SQLite; the largest
  archive imports in 11.2 s; image downloads level off at about 0.5 MB/s from 12 workers.
- Estimate, not measured: a Rust backend might bring the overview to 60 to 80 ms and the import to a
  few seconds. The 94 ms of the overview spent outside SQLite has not been profiled.

## Consequences
- Any program on this PC can call the API; the host check and the `X-Memoir` header only stop web
  pages. Open, not accepted by the owner: they were told on 2026-11-25 and did not answer on it. Such a
  program could read the library files directly anyway.
- The stack record's "a desktop shell adds nothing" understated the open-port difference; this record
  corrects it.
