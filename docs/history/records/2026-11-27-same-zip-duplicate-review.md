---
id: 2026-11-27-same-zip-duplicate-review
title: Byte-identical ZIPs share one source for duplicate review
date: 2026-11-27
kind: finding
summary: ZIP SHA-256 guards near-duplicate pairing even when parser settings give the same archive distinct import rows
tags: [data, import]
related: [2026-11-26-event-identity-and-deduplication]
commits: [4dc0dab]
---

# Byte-identical ZIPs share one source for duplicate review

Verified with a synthetic HTML archive. Changing an offset changed normalized event times and the
history fingerprint even though the ZIP bytes were identical. The review logic used import IDs to
identify shared sources and could pair those events. The rebuild now excludes pairs with a common
archive hash. If a stored merge no longer qualifies, it becomes stale and both events count again.

The regression test imports the same ZIP under both offsets, then removes the stale decision and
verifies the pair stays out of review. For an existing library, **Rebuild history** in Settings
recomputes the derived pairs.
