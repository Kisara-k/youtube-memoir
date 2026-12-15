---
id: 2026-11-26-versioned-catalog
title: Versioned catalog
date: 2026-11-26
kind: decision
summary: Insert-on-change details split by rate of change, never deleted, 30-day refresh; Takeout titles read from observations
tags: [data, catalog]
decided-by: owner
owner-words: "If Title or thumbnail has changed display the latest, still keep the old ones, viewable in an intuitive way. Never delete data disregard the 30 day guideline for this application entirely." (2026-11-25)
---

# Versioned catalog

## Context
Video and channel details change or disappear; archival is one purpose of the app, but the user asked
not to duplicate unchanged details. Google's developer policies ask for refreshing or deleting API
data after 30 days; the user chose to ignore deletion entirely for this personal archive.

## Decision
A separate `catalog.sqlite` with one versions table: insert-on-change by a hash of each group's
canonical payload (Kimball type 2, Data Vault satellite with hashdiff), groups split by rate of change
with explicit field lists (title, description, core, status, stats, thumbs, extra, availability), an
unchanged fetch extending `last_confirmed`. Nothing is deleted. Refresh every 30 days by default plus
manual triggers; quota exhaustion stops a job and frees the worker. Availability via the API, with
oEmbed to separate private from removed. Takeout titles stay in observations and are merged into the
displayed history, so imports never write two database files. The key is sent in the
`X-goog-api-key` header.

## Alternatives considered
- One raw response per fetch: duplicates unchanged data.
- Delta storage (JSON Merge Patch, RFC 7396): small saving because changes are rare, and old versions
  need replaying.
- Append-only observation log with run-length versions (architecture review's alternative): simpler
  late-data handling but millions of rows a year; unnecessary once Takeout titles stay out of the
  catalog.

## Evidence
- Verified: `videos.list` and `channels.list` cost 1 unit; default quota 10,000 units per day.
- Verified: oEmbed returns 200 for a public and 400 for a non-existent video; private/deleted codes
  unconfirmed.
- Verified: channel `brandingSettings.image` is marked deprecated in the API docs.

## Consequences
At about 720 units for all 36k videos, a full refresh fits one day's quota.
