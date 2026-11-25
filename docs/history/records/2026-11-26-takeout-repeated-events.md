---
id: 2026-11-26-takeout-repeated-events
title: Takeout repeats events across history files
date: 2026-11-26
kind: finding
summary: Ads appear in both watch and search history files of one export; multiplicity is now counted per history file
tags: [import, data]
---

# Takeout repeats events across history files

## Context
Multiplicity was defined as the highest count of an event identity within any single import, so
genuine repeats inside one export survive re-imports.

## What happened
While computing expected counts for the subset verification, ad watches turned out to appear in
both `watch-history` and `search-history` of the same export (same video, same second). Counting
per import gave those events multiplicity 2.

## Attempts and outcomes
Observations now record their source history file, and multiplicity is the highest count per
history file of any import. A regression test covers an event present in both files.

## Evidence
- Verified: fs0 export, 110 records became 105 events (the 5 ads collapse); kisaradw JSON export,
  3,442 records became 3,441 events.
- Verified: subset totals match independent counts from the archives: 4,347 watches, 1,200
  searches, 3,491 unique videos.

## Follow-up
None. Ads are excluded from insights by default, so earlier counts shown to users were unaffected.
