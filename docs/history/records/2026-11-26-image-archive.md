---
id: 2026-11-26-image-archive
title: Image archive
date: 2026-11-26
kind: decision
summary: Rule-selected image archive in thumbnails.sqlite with ETag revalidation; YouTube hotlinks for the rest
tags: [media]
decided-by: owner
owner-words: "Thumbnails prefer full archive limited subset options like n or more watches, timeline, and/or select channels etc, and having the option to fully archiving everything if preferred." (2026-11-25)
---

# Image archive

## Context
Thumbnails and channel images change and vanish with deleted videos; keeping earlier versions is
valuable. Archiving everything costs several GB, so the user wanted a rule-selected subset with an
"everything" option, and a single database file rather than loose image files for now.

## Decision
Images are stored once by SHA-256 in `thumbnails.sqlite` with per-slot versions. Main thumbnail and
frame 1: 1280x720 first, stepping down through 640x480, 480x360, 320x180 and 120x90; frames 2 and 3:
320x180 then 120x90; WebP before JPEG at each size; 404 placeholders never stored. Revalidation uses
`If-None-Match`; a 404 marks the slot gone and keeps its versions. Channel profile pictures (800x800)
and banners use the same store. Which videos and channels are archived is set by composable rules
(any/all/not) where "everything" is one predicate. Unarchived images load from YouTube. A view gives
readable paths for browsing the file with any SQLite tool.

## Alternatives considered
- Image files in folders: easiest to browse, but the user preferred one database file for now.
- Hotlink only: no archive. Archive on view only: loses images of videos deleted before viewing.

## Evidence
- Verified on three public videos: sizes and shapes of every variant; frames 1-3 exist at every size;
  ETag shared across sizes of one image group, 304 on `If-None-Match`; missing sizes return 404 with
  an identical placeholder.
- Verified: SQLite docs say small blobs (about 10 KB) read and write about 35% faster in the database
  than as files.
- Expected: about 93 KB per video with this profile (three samples).

## Consequences
Browsing images outside the app needs an SQLite tool or the export command.
