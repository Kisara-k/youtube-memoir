---
id: 2026-11-26-music-per-video-and-display-preferences
title: Music read per video; account and theme preferences; stable layout
date: 2026-11-26
kind: decision
summary: Displays treat a video as music if any view was on YouTube Music, without changing stored events; account order and colors live with the library, theme in the browser; loading never resizes fixed components
tags: [ui, data, performance]
decided-by: agent
---

# Music read per video; account and theme preferences; stable layout

## Context
The owner asked that the Music tag belong to the video rather than the single view (one Music view
makes the video music everywhere it is shown or filtered), without changing how data is stored; that
the account chips behave as toggles over a selection that starts full; for account order and theme
customization; and that fixed-size components stop collapsing while data loads or filters change.

## Decision
- **Music at query time.** `insights.music_clause()` classifies a watch by its video against an
  uncorrelated subquery of videos with any Music watch. No new column or table, so imports and
  rebuilds are untouched and the video page still shows each view's platform. Searches keep their own
  platform (they have no video). Effect on the full data set: 17,437 watches of music videos against
  10,388 views on Music before; Music plus YouTube still equals the total (67,312).
- **Account selection.** The URL keeps only a strict subset of accounts, or `none`; "every account" is
  the absence of the parameter, so it stays right when an account is added. The server reads
  `accounts=none` as matching nothing.
- **Preferences.** Account order and colors are library settings (they belong to the data and its
  backups). Mode, accent and surface tone are per browser in `localStorage`, applied before first
  paint. Accents are eight presets checked for 4.5:1 contrast in both modes, not a free color picker.
- **Stable layout.** Previous results stay (dimmed) during a filter change; text placeholders sit in
  the text's own line box; charts reserve their legend row; the account chips have a row of their own.
  Overview list cards are ten rows high, scroll inside the card and load 25 more rows near the end.

## Alternatives considered
- A stored `is_music` per video or a derived table: faster by tens of milliseconds, but it is the
  storage change the owner ruled out, and needs upkeep on every rebuild. Query time is 136 to 174 ms.
- Keeping preferences all on the server: theme then could not be applied before first paint without
  a round trip, so the page would flash.
- Skeleton blocks sized by guess: they still differ from the real content by a few pixels; rendering
  the real structure with placeholder values does not.

## Consequences
- Music share and Music filter figures are larger than before (by design).
- Measured on 2026-11-26: no `layout-shift` entries on reload of Overview, Videos, Channels, Searches
  and Settings; every Overview section kept one height while Include ads was toggled.
