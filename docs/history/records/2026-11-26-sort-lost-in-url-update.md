---
id: 2026-11-26-sort-lost-in-url-update
title: Column sort lost to a stale URL update; specification additions sorted by kind
date: 2026-11-26
kind: finding
summary: Clicking a new sort column did nothing because two setSearchParams calls in one event overwrote each other; one URL update now sets sort and direction; stable layout moved from R23 to N7
tags: [ui, bug, docs]
---

# Column sort lost to a stale URL update; specification additions sorted by kind

## Finding
On the Videos, Channels and Searches tables, clicking a column other than the current one did
nothing; clicking the current one did flip the direction. The click handler called two URL setters,
one for `sort` and one for `dir`. In react-router 7 (`lib/dom/lib.js`, `useSearchParams`) a
functional update receives the search params captured at the last render, so the second call built
the URL from params that did not yet hold the new `sort`, and dropped it. Flipping the direction
alone worked because it needs only one call.

## Fix
`useSort` changes `sort`, `dir` and `page` in one update; `useParam` documents that only one setter
may run per event. The video table also sorts by title (shown title, case ignored, untitled last) and
the Accounts sort it already had now works. AC22 covers sorting so the gap does not recur.

## Specification review
The owner asked whether the additions of the same day belong in SPEC.md. By SPEC's own rule ("what
must be true and why, not how"): R20, R21 and R22 stay as functional requirements, with R22's storage
locations moved out (they are design, in ARCHITECTURE.md). R23 mixed a quality with a layout choice:
the quality is now N7 with a measurable check, the list layout lives in DESIGN.md, and R23 is marked
replaced. Measurement results stay in history and the handoff, not in acceptance criteria.
