---
id: 2026-11-26-account-drop-order
title: Account order snapped back after a drop
date: 2026-11-26
kind: finding
summary: Drag transforms cleared before the settings query published its optimistic order. The card now places rows in the drop render
tags: [ui, bug]
related: [2026-11-26-overview-account-controls]
commits: [d8690e3]
---

# Account order snapped back after a drop

On the baseline, the first browser frame after pointer release still had the original DOM order.
dnd-kit had ended the drag while the account mutation's optimistic settings update was waiting on
query cancellation and subscriber notification. The next render moved the children and made
neighboring rows animate again.

The card now applies the proposed order in the same render that ends the drag. The existing settings
mutation still updates the shared cache, rolls back on errors, and reconciles with the server.

Verified with a synthetic library in desktop Edge and a 480 ms delayed save. The first frame after
release and the subsequent pending frames showed the dropped order. Overview at 1600 px and Settings
at 1024 px kept their row positions. A simulated save failure restored the prior order and showed the
error. Keyboard cancellation and drop were also checked. `pwsh -NoProfile -File scripts/verify.ps1`
passed ruff, 56 tests, frontend lint, type check and build.
