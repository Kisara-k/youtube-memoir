# Design

Visual direction and tokens for the web interface. Reference-grounded: derived from captured
analytics dashboards (KPI strip plus chart card, ranked lists with proportional bars, sidebar
navigation). Since 2026-12-12 the surfaces follow the owner's franziska-studio glass look (owner's
reference): green-tinted charcoal, a soft accent glow on the page, translucent panels with a faint
tinted hairline. Theme roles come from the shared theme-kit (`frontend/src/theme-kit/`, vendored
from `C:\Dev\Agentic\Tooling\ui-theming\theme-kit`; never edit the copy). Tokens live in
`frontend/src/styles/tokens.css`; components use only those variables.

## Layout
- Left sidebar 216 px (navigation grouped: Insights, Library, Archive), content area max 1440 px with
  24 px page padding; a sticky filter bar at the top of insight pages: account chips on a row of their
  own (height reserved before they load), then platform, period and ads. Date fields show `YYYY-MM-DD`.
- Regions are separated by surface shade and spacing: cards on the page plane, 12 px gaps, no outlines.
- Overview: up to 1520 px of content width. The KPI and activity card sits above the lists and the
  weekday-by-hour pattern. The two-column grid gives Videos and Accounts the larger tracks, then
  stacks at narrow desktop widths. List cards show ten 42 px rows with 2 px gaps and fixed headings.
  Ranked lists fetch 25 more rows near the end. The Accounts card uses the same inline metadata,
  right-aligned count and full-height proportional watch fill as the other ranked lists.
  Chromium scrollbars use a 5 px track with a slim thumb, a transparent background and no arrows.
  The thumb blends the active accent text color into the card surface, with the full accent text
  color on hover. Ranked fills and headings end before the scrollbar gutter.
- Account rows use a transparent grip. The dragged row retains its proportional hover fill; Escape cancels the drag. The current color
  swatch opens circular presets and saved colors, a selection ring, a plus button and move buttons.
  The same row controls appear in Settings.

## Stable layout
- A component whose size is known never changes it while loading or refiltering. Text still loading is
  an inline placeholder in its own line box (`Ph`); KPI tiles always render label, value and note lines;
  charts reserve their plot height and legend row; the heatmap grid is drawn in every state.
- After a filter change the previous result stays, dimmed (`.stale`), until the new one arrives.
  Detail pages keep the same item's data the same way, never another item's.
- Library tables append rows in the document flow, with column headers sticky beneath the filter bar. Account rename
  holds its row and column sizes through editing, errors and saving.
- Table rows have one height whatever their content: marks (Music, availability, title changed) sit
  inline at the end of the second line as 16 px badges, never on a line of their own.

## Tables
- Headers sort on click (numbers and dates descending first, text ascending first).
- Library result columns move by dragging a header (a 2 px accent bar shows where it lands) or with
  Alt+Left / Alt+Right on a focused header. No handles or menus; a ghost "Reset columns" button
  appears in the toolbar only while the order or widths differ from the default.
- Columns resize by dragging an interior header edge or with Alt+Shift+Left / Alt+Shift+Right
  (16 px steps). Space transfers between the two neighbors and the table stays fitted. The preferred
  column floor is 56 px. Cells clip with an ellipsis and long headers can wrap on narrow desktop.
- The video hero has a lower-right row of three 16:9 stills. It preserves those three positions when
  an image fails and fits the strip to the width beside the main thumbnail.

## Account splits
- Every watch or search count shows its split by account: a 52 x 6 px stacked bar in account
  colors, one segment per account, sized by share, with names and counts in its label. Where a table
  has an Accounts column (Videos, Channels, Searches) the bar sits there beside the number of
  accounts; elsewhere it sits to the left of the count in the Watches column, which still sorts by
  watches. Ranked lists and detail facts show it beside the count too.

## Your lists
- Sidebar group "Your lists" between Insights and Library: Playlists, Subscriptions, Comments,
  Clips and more. List pages show only the filters that apply (accounts; period where items are
  dated or watches are counted).
- Every list page is a library table in the Videos table's order: the subject (one shared video cell:
  thumbnail, title, then channel, length and inline badges), the list's own details, Watches,
  Accounts, then dates. "Watched" pairs the count with a 56 x 6 px share bar (series slot 1 on the
  hairline track). Visibility and "Subscribed" are 16 px mini badges.
- Playlists has two views in one segmented control, Videos (the default) and Playlists. The
  Playlists table selects rows with a plain checkbox column whose header ticks every listed row or
  clears; selected rows take the raised shade and the toolbar shows "N selected", a primary "Show their
  videos" and a ghost "Clear". No selection means every playlist and shows no ticks. The Videos view
  chooses playlists in a popover (filter field, All and None, grouped by account) and tags each video
  with up to two playlist chips (account dot and title, the earliest-added first) plus "+N"; "First
  added" is the earliest date across the chosen playlists.
- Videos never watched and not yet downloaded read "Title not downloaded yet" in muted text, with
  the video ID as the second line.
- Comments: Video, Comment (rich text clamped to two 18 px lines, Reply and Paid as leading mini
  badges, the whole text in the tooltip), Watches of the video, Account, Written. A per-year stacked
  chart sits above. Clips: Video, Clip, Part, Watches, Accounts, Made; music library: Video, Song,
  Artist and album, Watches, Accounts, Last watched; uploads: Video, Visibility, Watches, Accounts,
  Published.
- The video page adds an "On your lists" card (playlists, upload, library song, clips, then the
  comments as a compact message list) only when the video is on a list.

## Color roles
Every theme role derives from two seeds (accent, surface) in OKLCH: the seed's hue and a capped
chroma are kept, lightness is fixed per role. Default seeds: surface `#2f6f5a`, accent `#5fe0a8`.

| Role (memoir token: kit token) | Dark lightness | Light lightness |
|---|---|---|
| Page plane (`--page`: `--t-bg`), plus `--page-glow` | 0.183 | 0.962 |
| Card (`--card`: `--t-panel`) | 0.216 at 74% opacity (glass) | 0.995 at 72% |
| Sticky headers, swatch rings (`--card-solid`) | 0.216 opaque | 0.993 opaque |
| Popovers, dialogs (`--popover`, blurred) / tooltips (`--popover-solid`) | 0.25 at 90% / opaque | 0.99 |
| Raised, hover, list bar | light tint at 6%, 10%, 5% | dark tint at 5.5%, 9.5%, 5% |
| Hairline / input border | light tint at 9% / 16% | dark tint at 10% / 20% |
| Text primary, secondary, muted | 0.945, 0.76, 0.64 | 0.24, 0.42, 0.50 |
| Accent (primary button, white text) | seed lightness clamped to 0.38 to 0.50 | same |
| Accent text, focus ring | clamped to 0.77 to 0.86 | clamped to 0.36 to 0.46 |
| Warning / danger / good text | `#e6b455` / `#f0736a` / `#4cc38a` | `#a16207` / `#b91c1c` / `#15803d` |

Glass: cards are translucent over a fixed page glow (accent at 7% top left, surface at 16% bottom
right); they carry a 1 px inset hairline (`--card-border`) and a faint top highlight. Blur
(`backdrop-filter`) is used only where content passes beneath: the filter bar, popovers and dialogs.
Solid material makes panels and fills opaque and drops the glow.

Customization (Settings, Appearance): Sync (use the theme shared with other apps on this computer,
or this app's own); theme mode (match system, light, dark); material (glass, solid); nine accent seed
presets (Mint default, Tempo, indigo, blue, teal, orange, rose, violet, slate) plus the saved-palette
control; surface presets Green (default), Neutral, Cool, Warm plus a custom tint; corners Sharp 2,
Small 5, Medium 8 (default), Round 12 px; outlines None, Subtle (default), Strong. The palette control
opens a saturation and hue picker with a hex value and preview; Add color keeps it as a reusable
swatch, with Delete color in its context menu. The theme is stored by the backend (`/api/theme`);
the browser keeps only a pre-paint cache and the saved palette. The sidebar mark follows the accent.

Data colors: Sky, Tangerine, Peacock, Gold, Flamingo, Basil, Lavender and Tomato, in that slot order.
Dark surfaces use brighter swatches and light surfaces use deeper values. Custom account colors
retain their hue with lightness bounded for the active theme. The default slot is derived from
account ID order, and a single aggregate series uses slot 1.
Accounts appear in the user's chosen order in filters, stacks, legends and the accounts card. Magnitude (weekday by
hour) uses a one-hue blue ramp. Text never takes a series color; a dot or swatch beside it does.

## Type
- System sans (`Segoe UI` on Windows). Page title 22 px / 600. Card title 13 px / 600.
- Labels and table headers 12 px / 600, uppercase with 0.02em tracking.
- KPI values 22 px / 600 (proportional figures); body 14 px; tables 13 px with tabular figures.

## Shape and spacing
- Spacing scale 4, 8, 12, 16, 24, 32. Radii follow the Corners setting (base r, default 8 px): cards
  r, controls 0.625 r, list bars and chart data-ends 0.5 r.
- Controls 30 px high; table rows 34 px; inputs have a shaded fill and one muted border.
- Buttons: primary filled accent; secondary shaded (`raised`) with hover one step lighter; ghost for
  utility actions. Focus: 2 px accent ring with 2 px offset.

## Charts
- Columns at most 24 px thick with a 2 px surface gap between stacked account segments; 4 px rounded
  data-ends; hairline gridlines; a legend whenever two or more accounts are shown. The timeline tooltip
  follows the selected column, flipping to its left when there is insufficient space on the right.
- Tooltips use a shared theme surface and can show a data-color dot. Interactive controls reveal them
  on hover or focus, with Escape to dismiss.
- Every chart has a table view (the tables on the Videos, Channels and Searches pages, or a toggle).

## Thumbnails
- 16:9 frames with `object-fit: cover` (4:3 variants are cropped to hide letterbox bars); archived
  images come from the local archive, others load from YouTube lazily; a neutral placeholder on failure.
