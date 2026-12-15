---
id: 2026-11-26-html-conversion
title: HTML conversion
date: 2026-11-26
kind: decision
summary: Takeout HTML is converted to Takeout JSON records first, accepting all activity types and recording ads as JSON does
tags: [import]
decided-by: owner
owner-words: "use this as an established baseline to preprocess html history files (both search and watch history), don't work with raw html files for those" (2026-11-25)
---

# HTML conversion

## Context
Six of the seven exports with history are HTML, one is JSON. The user supplied an established
HTML-to-JSON conversion procedure to use as the baseline instead of working with raw HTML elsewhere.

## Decision
The reader converts HTML into Takeout JSON records using that procedure's parsing rules, extended to:
accept every activity type (Watched, Searched for, Viewed, Visited, Used ...) instead of refusing the
file; store the ad "Watched at ..." line as `description` and "Details" captions as `details`, as
Takeout JSON does, and end `products` at the next caption heading. Everything downstream handles only
JSON records. Unknown time zone abbreviations stop the import and can be configured.

## Alternatives considered
- Run the baseline unchanged as a pre-processing step: refuses 5 of 12 HTML files.
- Port it unchanged and skip unsupported records: loses community posts and misreads ad times as
  channel names.

## Evidence
- Verified: all 12 HTML files convert; on the 7 files the baseline accepts, every non-ad record is
  identical field by field (about 42,800 records); the 10 ad records differ only in the intended
  fields (description, details, products, subtitles).
- Verified: all exports are English with "IST" (UTC+05:30) timestamps.

## Consequences
Localized exports (other languages or date formats) are not supported yet and fail with a record
number.
