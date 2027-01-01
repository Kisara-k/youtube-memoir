# Design

Visual direction and tokens for the web interface. Reference-grounded: derived from captured
analytics dashboards (KPI strip plus chart card, ranked lists with proportional bars, sidebar
navigation). Since 2026-12-12 the surfaces follow the owner's franziska-studio glass look (owner's
reference): green-tinted charcoal, a soft accent glow on the page, translucent panels with a faint
tinted hairline. Color roles come from the workspace's theme-kit (`src/youtube_memoir/web/theme_kit/`
and `frontend/src/theme-kit/`, vendored from the workspace library `Libraries/theme-kit`, whose DESIGN.md
and research/ give the reasons; never edit the copies). Every
styling value apps share is in the kit's `ui/tokens.css`; values only this app uses (charts, account
colors, sidebar and page widths) are in `frontend/src/styles/tokens.css` as `--app-...`. Stylesheets
and components use only those variables.

## Layout
- Left sidebar 216 px, wider with large text (navigation grouped: Insights, Library, Archive), content area max 1440 px with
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
The app's appearance settings are its own, all in its `appearance.toml`. A preset is a named set of all
those settings (built in: Glass Green, which a new install starts from; Tempo; Graphite). The backend
resolves every role and serves the result as `/api/theme.css`. Each role is measured against every
background it is used on and adjusted in lightness until it passes WCAG 2.2: 4.5:1 for text, 3:1 for
control borders, focus and the accent fill. Under more contrast the targets are 7:1 and 4.5:1. So
the values below are starting points, not fixed values; the kit's `vectors/resolve.v1.json` has the
resolved colors.

| Token | Kit role | Notes |
|---|---|---|
| `--ui-page-bg`, `--ui-page-glow` | `--t-bg`, `--t-glow-1`, `--t-glow-2` | the glow gradient is composed in the token file (accent top left, surface top right) |
| `--ui-panel-bg`, `--ui-panel-bg-solid` | `--t-panel`, `--t-panel-solid` | glass panel alpha is solved per theme (Glass Green dark: 0.87) |
| `--ui-popover-bg`, `--ui-popover-bg-solid` | `--t-overlay`, `--t-overlay-solid` | popovers, dialogs and the sticky filter bar; near-opaque so text passes over any content |
| `--ui-panel-border-color` | `--t-outline` | panel edge, from Border strength, Panels |
| `--ui-line-color` | `--t-line` | dividers, gridlines, empty bar tracks |
| `--ui-focus-color` | `--t-focus` | one color for every focus style |

Text, accent and raised colors are used under their kit names (`--t-text-2`, `--t-accent`, `--t-raised`);
text is at least 4.5:1 on every surface, control borders 3:1. Errors, warnings, success and information use
`--ui-danger`, `--ui-warning`, `--ui-success` and `--ui-info`: their values are the first lines of
`frontend/src/theme-kit/ui/tokens.css`, changed in the library.

Glass: panels are translucent over the page glow and carry a 1 px inset outline. Blur is used only
where content passes beneath: the filter bar, popovers and dialogs. The Transparency effects setting
decides: System is glass unless Windows (its "Transparency effects" switch, which the backend also
reads) or the browser asks for reduced transparency; On is glass even then; Off is solid. More contrast
and forced colors are always solid.

Customization (Settings, Appearance):
- Preset: a list with "No preset" first. Choosing a preset applies it: its settings are copied into
  this app's settings once. "Modified" appears beside it when the app's settings have since moved
  away. The options button beside it holds Rename and Delete (not for built-in presets) and Open
  presets folder.
- Sync with preset: a switch. On, a change here is saved to the preset and a change to the preset
  appears here; the line beside it says which state it is in. Off, or with no preset, the app's
  settings are only its own. It is disabled, with the reason, until a preset is chosen.
- Mode: match system, light or dark.
- Font, Text size (85 to 130%, text only) and Density (levels from spacious to densest). No Zoom: the browser's own
  zoom does it.
- Animation effects and, below it, Transparency effects: system, on or off. System follows the Windows setting
  of the same kind, and a line beside it says so when Windows has it off.
- Increase contrast, as a switch.
- Every control starts on the same left edge. The ring of a chosen color is drawn inside its circle, so it
  does not stick out past that edge, and a toggle bar's highlight reaches the bar's edge.
- Colors: accent color and background color, each a row of swatches (five presets each) plus the
  saved-palette control for a custom color.
- Corner rounding and Border opacity have the same three rows: Panels, Input fields, Buttons, each a
  slider with an editable value (0 to 20 px, and 0 to 100%).
- Input fields and Buttons end with a link icon after the value box, with no button chrome: muted when
  off, the accent color when linked. Linked, Input fields follow Panels and Buttons follow
  Input fields, and the slider only shows the value. Unlinking keeps the value and frees the slider. Every
  link starts on. The tooltip on each toggle says what it links.
- Sliders restyle the page live while dragged and save once on release. Linked sliders move along with
  the one being dragged.
- Each change is saved at once and the page restyles. "Save as new preset" writes the current look
  as a preset and selects it; it is the last entry of the preset list. "Discard changes" applies the preset again.
  Changes to presets, and discarding, can be undone from their notification.
- The word "theme" is not used on screen: the sidebar button says Light mode or Dark mode.
- A note appears when the accent had to move noticeably to stay readable. Problems in the settings
  or preset files are listed under the card.
- Everything on the card is part of a preset, so applying one can change every setting, mode included.
  The card is the kit's `AppearanceSettings`, the same in every app.
- A field border under 100% is below 3:1 edge contrast, and Increase contrast restores the full border;
  the card does not explain that.
- Settings follows `frontend/src/theme-kit/ui/README.md`, "Settings pages": wording from shipping apps,
  everything applies at once (Preferences has no Save button), units inside number fields.
- The time zone is a searchable dropdown (`Combobox`). The API key card says only that the key stays
  on this computer; when the key comes from an environment variable the field is replaced by that
  reason. The Input fields border slider shows "Set by Increase contrast" while that switch is on.

## Controls
Consistency comes first: a change to how one control looks or behaves is made to every control with the
same trait, in the shared rule, in the same commit. Feedback that points at one screen is read as a general
rule: it goes into the kit (`Libraries/theme-kit`, `web/ui`) once and every screen of every app uses it, never into that screen's own code.

Every control comes from `frontend/src/theme-kit/ui/` (its README has the convention, the control list and
the sources). No control is drawn by the browser: dropdowns are `Select`, or `Combobox`
when the list is long enough to search, never a `<select>`; number fields are `NumberField`, dates are `DateField`,
checkboxes and radios are restyled, hover text goes through `Tooltips`, and confirmations of a save
are toasts. A toast has Undo when the app can take the action back completely (list and reasons:
[record](history/records/2027-01-02-undo-for-what-is-easily-regretted.md)). An undo refuses, in a sentence, when the thing has changed since. A message that stays in the page is `Notice`
(`components/ui.tsx`), a search is `SearchField`. Component tokens are `--ui-<part>-<property>[-<state>]`, defined from the kit's `--t-*`
roles. Styles are in cascade layers `ui-kit, app, theme, user`; the last two are reserved for theme
files and snippets.

Data colors: Sky, Tangerine, Peacock, Gold, Flamingo, Basil, Lavender and Tomato, in that slot order.
Dark surfaces use brighter swatches and light surfaces use deeper values. Custom account colors
retain their hue with lightness bounded for the active theme. The default slot is derived from
account ID order, and a single aggregate series uses slot 1.
Accounts appear in the user's chosen order in filters, stacks, legends and the accounts card. Magnitude (weekday by
hour) uses a one-hue blue ramp. Text never takes a series color; a dot or swatch beside it does.

## Motion
Motion answers the user; it never makes them wait. Values are the `--ui-duration-*`, `--ui-ease-*` and
`--ui-*-scale` tokens.
- Text boxes, number fields and dropdowns do not change on hover; focus marks them.
- Everything else that can be clicked answers twice: the highlight is there the moment the pointer is and
  fades out in 0.15 s, then a press shrinks it within 0.1 s. Bare text (links, table headers) only fades.
  Two controls answer a press in their own way: a switch thumb stretches, a step arrow nudges.
- Color circles, link icons and slider handles grow 5% under the pointer (`--ui-hover-scale`), since they
  have no background to highlight.
- What is chosen glides from the old choice to the new one in 0.25 s: toggle bars, the sidebar page and
  the charted figure on Overview. A switch thumb slides and stretches while held, a tick grows in, a
  held slider thumb gets a halo, a step arrow nudges the way the number goes.
- Popovers, menus, dropdowns and dialogs enter from 96% in 0.18 s and close at once. Moving through a
  list by keyboard or pointer is never animated. After one tooltip, the next opens at once.
- Transitions name their properties, never `all`.
- With Animations off (or System, when Windows has them off) nothing moves, fades or changes size: loops
  stop and every change is immediate. Colors still answer hover and press.
- A pair of controls is a mirror image: a number field's two arrows keep the same distance to their own
  edge, at rest and pressed, at every display scaling.

## Type
- The Font setting, by default the system sans (`Segoe UI` on Windows); sizes below are at text size 100%.
  Titles use the kit's roles: page 22, section 17, card 13, group 11 px, all 600.
- Labels and table headers 12 px / 600, uppercase with 0.02em tracking.
- KPI values 22 px / 600 (proportional figures); body 14 px; tables 13 px with tabular figures.

## Shape and spacing
- Fields side by side share columns (`.field-grid`), so rows line up.
- Spacing is the kit's scale (`--ui-space-*`), smaller in compact; fixed heights are `--app-...-height`
  tokens that shrink with it. Radii follow the Corners setting (base r, default 8 px): cards
  r, controls 0.625 r unless Control corners says otherwise, list bars and chart data-ends 0.5 r.
  Chips, badges and tags use three times the control radius, so they are pills unless corners are tight.
- Controls 30 px high (26 in compact); table rows 34 px; inputs have a shaded fill and one muted border.
- Buttons: primary filled accent; secondary shaded (`raised`) with hover one step lighter; ghost for
  utility actions. Focus is one accent line on every control, never a line beside a border
  (ui-kit README).

## Charts
- Columns at most 24 px thick with a 2 px surface gap between stacked account segments; 4 px rounded
  data-ends; hairline gridlines; a legend whenever two or more accounts are shown. The timeline tooltip
  follows the selected column, flipping to its left when there is insufficient space on the right.
- A tooltip shows for the control under the pointer, or for keyboard focus when nothing is hovered.
  Clicking changes neither: the tooltip stays while the pointer is on the control and goes when it
  leaves. Its text follows the control, so a toggle's tooltip changes with its state. Escape hides
  it until the pointer and focus have left the control.
- Tooltips use a shared theme surface and can show a data-color dot. Interactive controls reveal them
  on hover or focus, with Escape to dismiss.
- Every chart has a table view (the tables on the Videos, Channels and Searches pages, or a toggle).

## Thumbnails
- 16:9 frames with `object-fit: cover` (4:3 variants are cropped to hide letterbox bars); archived
  images come from the local archive, others load from YouTube lazily; a neutral placeholder on failure.
