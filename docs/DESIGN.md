# Design

Visual direction and tokens for the web interface. Reference-grounded: derived from captured
analytics dashboards (KPI strip plus chart card, ranked lists with proportional bars, sidebar
navigation), adapted to a charcoal dark theme and a matching light theme. Tokens live in
`frontend/src/styles/tokens.css`; components use only those variables.

## Layout
- Left sidebar 216 px (navigation grouped: Insights, Library, Archive), content area max 1440 px with
  24 px page padding; a sticky filter bar at the top of insight pages: account chips on a row of their
  own (height reserved before they load), then period, platform and ads.
- Regions are separated by surface shade and spacing: cards on the page plane, 12 px gaps, no outlines.
- Overview: one card holding the KPI strip and the main activity chart; below, a two-column grid of
  ranked-list cards and the weekday-by-hour pattern. Each list card is ten rows high and scrolls inside
  the card (header row pinned), loading 25 more rows shortly before the end.

## Stable layout
- A component whose size is known never changes it while loading or refiltering. Text still loading is
  an inline placeholder in its own line box (`Ph`); KPI tiles always render label, value and note lines;
  charts reserve their plot height and legend row; the heatmap grid is drawn in every state.
- After a filter change the previous result stays, dimmed (`.stale`), until the new one arrives.
  Detail pages keep the same item's data the same way, never another item's.
- Lists of unknown length (tables) may grow downward as they load.
- Table rows have one height whatever their content: marks (Music, availability, title changed) sit
  inline at the end of the second line as 16 px badges, never on a line of their own.

## Tables
- Headers sort on click (numbers and dates descending first, text ascending first).
- Video table columns move by dragging a header (a 2 px accent bar shows where it lands) or with
  Alt+Left / Alt+Right on a focused header. No handles or menus; a ghost "Reset columns" button
  appears in the toolbar only while the order or widths differ from the default.
- Columns resize by dragging a header's right edge (a 7 px hit area; a short hairline at rest, a full
  2 px accent line on hover or while dragging) or Alt+Shift+Left / Alt+Shift+Right (16 px steps),
  minimum 56 px. Until the first resize the table fills its card; the first resize fixes every column
  at its current width (fixed table layout), so only the dragged edge moves and the table may scroll
  sideways or end short of the card. Cells clip with an ellipsis.

## Color roles
| Role | Dark | Light |
|---|---|---|
| Page plane | `#141414` | `#f4f4f5` |
| Card surface | `#1c1c1c` | `#ffffff` |
| Raised / selected / hover | `#262626` | `#f0f0f2` |
| List bar (proportional fill) | `#2a2a2d` | `#ececf3` |
| Hairline / gridline | `#2a2a2a` | `#e4e4e7` |
| Text primary | `#ececec` | `#18181b` |
| Text secondary | `#a3a3a3` | `#52525b` |
| Text muted | `#8a8a8a` | `#71717a` |
| Accent (primary button) | `#5b5bf0` | `#4f46e5` |
| Accent text, focus ring | `#8b8ff8` | `#4338ca` |
| Warning / danger text | `#f0b44c` / `#f07a7a` | `#a16207` / `#b91c1c` |

Customization (Settings): theme mode (match system, light, dark); eight accent presets (indigo default,
blue, teal, green, orange, rose, violet, slate), each with a dark and a light `--accent` that carries
white text at 4.5:1 or more and an `--accent-text` for text and focus rings; surface tones neutral
(default, the table above), cool and warm, each a full set of plane, card, raised, bar, hairline and
input colors. Hover shades are derived with `color-mix`. Presets only, no free color input, so every
combination keeps its contrast.

Data colors: the validated eight-slot categorical palette (dark steps on dark, light steps on light),
one slot per account: by account id order unless the user picks one; a single series uses slot 1.
Accounts appear in the user's chosen order in filters, stacks, legends and the accounts card. Magnitude (weekday by
hour) uses a one-hue blue ramp. Text never takes a series color; a dot or swatch beside it does.

## Type
- System sans (`Segoe UI` on Windows). Page title 22 px / 600. Card title 13 px / 600.
- Labels and table headers 12 px / 600, uppercase with 0.02em tracking.
- KPI values 22 px / 600 (proportional figures); body 14 px; tables 13 px with tabular figures.

## Shape and spacing
- Spacing scale 4, 8, 12, 16, 24, 32. Card radius 8 px, controls 6 px, list bars and chart data-ends 4 px.
- Controls 30 px high; table and list rows 34 px; inputs have a shaded fill and one muted border.
- Buttons: primary filled accent; secondary shaded (`raised`) with hover one step lighter; ghost for
  utility actions. Focus: 2 px accent ring with 2 px offset.

## Charts
- Columns at most 24 px thick with a 2 px surface gap between stacked account segments; 4 px rounded
  data-ends; hairline gridlines; a legend whenever two or more accounts are shown; crosshair tooltip.
- Every chart has a table view (the tables on the Videos, Channels and Searches pages, or a toggle).

## Thumbnails
- 16:9 frames with `object-fit: cover` (4:3 variants are cropped to hide letterbox bars); archived
  images come from the local archive, others load from YouTube lazily; a neutral placeholder on failure.
