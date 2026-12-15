---
id: 2026-11-26-resizable-columns
title: Video table columns resize by moving only the dragged edge
date: 2026-11-26
kind: decision
summary: Dragging a header edge (or Alt+Shift+arrows) fixes every column at its current width and changes only that one; the table may scroll or end short of the card rather than stretch other columns
tags: [ui]
decided-by: agent
---

# Video table columns resize by moving only the dragged edge

## Decision
The owner asked for column resizing (R25). The first resize measures every header and switches the
table to a fixed layout with those widths; afterwards only the dragged column changes, and the table's
width is the sum of the columns. Widths are stored in the browser (`memoir-colwidths-videos`) beside
the column order, and Reset columns clears both.

## Alternatives
- Keep the table at the card's width and let one flexible column (Video) absorb the difference. Then
  dragging the Video edge, or narrowing the last column, would not move the edge under the pointer, or
  would resize a column the user did not touch.
- Stretch columns proportionally when they sum to less than the card (fixed layout at 100% width).
  The dragged edge then moves less than the pointer and every other column shifts.
Moving exactly the dragged edge is how file lists in Explorer and Finder behave; the cost is a gap at
the card's right edge or a horizontal scroll, which the user controls and can reset.

## Details
Widths are measured rounded up, since a header sized to its text loses a fraction of a pixel otherwise
and shows an ellipsis. The handle stops pointer events from reaching the sort button and blocks the
header's native drag, so resizing never sorts or moves a column.
