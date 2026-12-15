---
id: 2026-11-26-event-identity-and-deduplication
title: Event identity and deduplication
date: 2026-11-26
kind: decision
summary: Observations plus derived events keyed by account, kind, item and second; multiplicity max per import; union with near-duplicate pairing
tags: [data, import]
decided-by: owner
owner-words: "d2 union is good, but if viable include a check or so to resolve near timestamp duplicates to resolve the re-timestamped issues." (2026-11-25)
---

# Event identity and deduplication

## Context
Exports of the same account overlap in time and are re-imported over years. Deduplicating on the
timestamp alone merges different videos watched in the same second. Google's stored history also
changes between exports.

## Decision
Keep every record as an observation; derive events with identity (account, kind, item, UTC second).
Multiplicity is the highest count of an identity within any single import, so re-imports never inflate
counts and genuine repeats inside one export survive. Combine exports as a union. Pair possible
re-timestamped duplicates across imports (each missing from the other's covered period): merge
automatically up to 10 s, review up to 10 min, with reversible decisions stored by natural identity.
Watches lacking a video ID adopt the single ID-bearing watch at the same second from another import.
Observations can be re-read under a newer parser; earlier runs are superseded, not deleted.

## Alternatives considered
- Timestamp-only deduplication: drops distinct events (130 in the current archives).
- Newest export authoritative for its period: honours deletions but loses events present only in
  older exports (209 in the measured overlap).
- Precomputed summary tables: dropped after review; GROUP BY over indexed events is expected to meet
  the 500 ms budget and supports every filter.

## Evidence
- Verified: HTML times truncate JSON milliseconds (5,317 of 5,526 overlap events match by truncation,
  2,692 by rounding) on two exports of one account taken 16 months apart.
- Verified: in that overlap, 52 one-to-one pairs of mutually unmatched same-video events; 4 within
  6 s, 8 within 20 s, 14 within 3 min, the rest spread over hours.
- Verified: no exact duplicate records inside any single export; 4-39 distinct items share a second
  per file.
- Reported (architecture review): ID-less removed-video watches could double count across exports.

## Consequences
Thresholds rest on one overlapping pair of exports and are configurable. An identity with multiplicity
above 1 is never paired.
