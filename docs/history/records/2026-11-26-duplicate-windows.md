---
id: 2026-11-26-duplicate-windows
title: Duplicate windows widened to 10 minutes automatic, 2 hours review
date: 2026-11-26
kind: decision
summary: Cross-export pairs merge automatically up to 10 min apart and go to review up to 2 h; the defaults were 10 s and 10 min
tags: [data, import]
decided-by: owner
owner-words: "Set the automerge limit to 10 minutes and widen the review itself to 2 hours." (2026-11-26)
---

# Duplicate windows widened to 10 minutes automatic, 2 hours review

## Context
The legacy July 2025 exports overlap the current exports of kisara2011, novalancs and ray. With the
original defaults (merge up to 10 s, review up to 10 min) most cross-export re-timed pairs were left
unpaired. Pairs are only ever formed between views that each appear in a single, different export.

## Decision
Defaults are now 600 s (automatic) and 7,200 s (review), owner's choice while in development. Both
remain library settings. SPEC R5 and ARCHITECTURE updated.

## Alternatives considered
- Keep 10 s / 10 min: leaves cross-export pairs between 10 min and hours apart counted twice.
- 24 h review: catches more re-timed pairs but about 590 to review on this data.

## Evidence
- Verified, replay on a copy of the library: cross-export pairs per account (kisara2011 / novalancs /
  ray) were 17 / 119 / 24 within 10 min and 26 / 170 / 42 within 2 h; growth flattens after about a
  day (50 / 499 / 121 at 2 days). The same pairing rules applied inside one export would give
  0 / 43 / 2 at 10 min and 375 / 3,994 / 1,008 at 2 days, so those are rewatches and stay unpaired.
- Verified: after the change the default library rebuilt to 160 auto-merged and 78 pending pairs.

## Consequences
Two genuine views of one video within 10 minutes, each recorded by only one of two overlapping
exports, are merged automatically; decisions remain reversible on the review page.
