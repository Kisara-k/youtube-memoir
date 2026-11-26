---
id: 2026-11-26-legacy-history-import
title: Legacy app history rebuilt as Takeout JSON and imported
date: 2026-11-26
kind: finding
summary: July 2025 exports kept by the legacy app were rebuilt as Takeout JSON zips; 2,154 events missing from newer exports and three new accounts were imported without duplicates
tags: [import, data]
---

# Legacy app history rebuilt as Takeout JSON and imported

## Context
The legacy pandas app (git-excluded `legacy-app/`) kept history from July 2025 Takeout exports of
ten accounts: original JSON for every search file and one watch file, and only spreadsheets for five
watch files (nova, ray, tbc, tgp, vxd). Its spreadsheet step drops `products` and `activityControls`,
collapses one-element lists and gives subtitle and ad-detail columns the same name.

## What happened
`legacy-app/reconstruct_takeout.py` rebuilds one zip per account in the app's Takeout layout,
copying original JSON unchanged and reversing the spreadsheet step elsewhere (`products` and
`activityControls` inferred). Zips are named after the current account labels. The joined and
aggregated workbooks hold nothing the per-account files lack. `legacy-app/validate_dedup.py` replays
the current imports into a throwaway library and checks each legacy import there first.

## Evidence
- Verified: on the nine files with both JSON and spreadsheet, the reversal matches the JSON exactly
  apart from the dropped fields; the inferred activity controls match 5,524 of 5,529 ks records.
- Verified: ks matches kisara2011 by channel ID and 96.6% of events; nova matches novalancs (95.3%),
  ray matches ray (96.9%); ds1, dw and kdt are fully contained in their current exports and were not
  imported. tbc, tgp and vxd match no current export.
- Verified: importing into the default library added 209, 1,512 and 433 events to kisara2011,
  novalancs and ray, exactly the legacy-only identities; no shared event's multiplicity rose; 52
  pairs auto-merged and 108 await duplicate review. Watches 60,232 -> 67,420, searches 15,038 -> 16,289.
- Backup taken first: `%LOCALAPPDATA%\YouTube Memoir\backups\20261126-081626`.

## Follow-up
Review the 108 pending near-duplicate pairs. kd (one search) is unconfirmed as kisarakd and was not imported.
