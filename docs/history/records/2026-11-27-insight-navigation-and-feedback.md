---
id: 2026-11-27-insight-navigation-and-feedback
title: Insight views remember filters and sorting
date: 2026-11-27
kind: decision
summary: Sidebar navigation restores visited query state, timeline callouts flip by the active bar, and palette and account controls keep their state during edits
tags: [ui, settings]
decided-by: agent
related: [2026-11-26-account-drop-order, 2026-11-26-library-tables-and-compact-controls]
commits: [beebcf7]
---

# Insight views remember filters and sorting

The owner asked: "Filters and sorting should persist when switching tabs but not necessary persist re
opening, handle this appropriately per best design practices, search the web." (2026-11-27)
The URL remains the source of truth for the visible view so a link can reproduce its filter and sort.
The shell remembers other views in memory for the current visit. On a first visit, insight views inherit
the shared filters from the current URL. Dates expand at commit time, and the API applies the video
watch threshold to grouped results before counting or paging.
[React Router state management](https://reactrouter.com/explanation/state-management)

The timeline tooltip previously clamped a cursor-relative position by an assumed tooltip width.
Measuring the callout and using the highlighted bar's edges lets it switch sides before it overlaps.
The shared tooltip presentation follows Tempo's viewport fitting, focus and pointer support, and
themed surface. [Tempo Calendar tooltip](https://github.com/Kisara-k/calendar-app/blob/d0f679cfa7f426bdaa4f29713f0f2e1a14939472/components/calendar/CalendarTooltip.tsx)

The earlier drop fix stopped the account order reverting for a frame. On a delayed settings save the
controls still dimmed, and the mutation read settings again after the successful write. Pending account
edits now keep the same visual styling and reconcile the response directly into the shared cache.
Ranked lists regain 8 px at the inline end while keeping a separate scrollbar gutter.

Applying a custom color is independent of adding it to the shared browser palette. Deleting a swatch
from its context menu keeps existing selections, and active accent tokens also color the sidebar logo.
