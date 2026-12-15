---
id: 2026-12-15-no-shared-appearance
title: The appearance is the app's own; sharing between apps is removed
date: 2026-12-15
kind: decision
summary: An app never shares its styling. The Sync switch and the follow setting are gone from the app; a formerly shared appearance is copied into the app's file once
tags: [ui, design, settings]
decided-by: agent
related: [2026-12-12-theme-kit-2, 2026-12-15-ui-kit-controls]
commits: []
---

# The appearance is the app's own; sharing between apps is removed

## Decision
Having a shared appearance was wrong. Every application has its own settings for all of its
styling. Sharing and synchronization are the job of a manager application (Atlas), never of an app.
This supersedes the sharing part of [theme-kit 2](2026-12-12-theme-kit-2.md): the shared
`appearance.toml`, `follow = "shared"` as the default, and the "Sync" row in Settings.
Correction (2026-12-16): the owner asked for this from a side chat, relayed to the agent as "remove
"shared appearance" entirely"; their own words are not in the saved chats, so it is recorded as agent.

## What changed here
- `web/theme.py` creates the store app-owned. `follow` is gone from the patch body and the state,
  and `paths` no longer lists a shared or app file. Settings has no Sync row.
- `own_appearance` runs at every start. If the app's `appearance.toml` does not say
  `follow = "app"`, it was following the shared file: its theme, mode, contrast, palette and
  overrides are copied into the app's file (overrides of the copied themes replace the app's stale
  ones), and the file is marked `follow = "app"`. The shared file is not changed or deleted. A
  hand-written `follow = "shared"` is undone the same way at the next start.

## Not changed, pending the owner
- `Libraries/theme-kit` still contains the shared mode (`follow`, the shared `appearance.toml`,
  `default_follow`). The vendored copy is identical to the library and was not edited; the app just
  never uses that mode.
- Theme files still live in `%APPDATA%\Agentic\theme\themes\`, which any app using the kit
  reads. Whether they become per app is undecided.
