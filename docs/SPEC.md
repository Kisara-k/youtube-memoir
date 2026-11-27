---
status: active
updated: 2026-11-27
---

# Specification: youtube-memoir

Required product behavior: what must be true and why, not how. Design is in
[ARCHITECTURE.md](ARCHITECTURE.md), work in [PLAN.md](PLAN.md). Requirements and acceptance criteria
exist only here (no separate PRD or requirements document); other documents refer to their ids.

## Objective
People who use several YouTube accounts have their history split across separate Google Takeout
exports, in two formats (HTML and JSON), with overlapping date ranges between exports. YouTube Memoir
combines these exports into one local archive that answers "what did I watch and search, when, how
often, and on which account", keeps the record intact as exports are re-imported over the years, and
preserves video and channel details (titles, thumbnails, channel identity) even after they change or
disappear from YouTube. Success: every export imports without manual pre-processing, counts never
inflate on re-import, real rewatches are never lost, and insights are available across all accounts
and for each account.

## Users and scenarios
One person on one Windows PC, with Takeout archives from several of their accounts.

### S1 (P1): Import exports and see combined insights
The user imports several Takeout archives (some HTML, some JSON, one without history), labels each
account, and opens an overview with totals, activity over time, top videos, channels and searches,
across all accounts or for one. Independent check: import the test subset and compare the overview
numbers with counts computed directly from the archives.

### S2 (P1): Explore videos and searches
The user browses a table of every watched video with its watch count, first and last watch, per-account
counts and yearly trend; filters by account, period, YouTube or YouTube Music and text; opens a video to
see every watch on a timeline. The same for searches. Independent check: the table rows for known
videos match the archive entries.

### S3 (P1): Re-import overlapping exports safely
The user later imports a newer export of an account already imported. Counts grow only by genuinely new
activity; the same archive imported twice is recognised and skipped. Independent check: import the
same and a trimmed overlapping archive and compare totals.

### S4 (P2): Enrich and archive details
With their own YouTube Data API key, the user fetches titles, channels and other details, refreshes them
periodically or on demand, and archives thumbnails and channel images for a chosen subset. Changed
titles and images show the latest version with the earlier ones still viewable. Independent check:
fixture-based tests of the refresh and archive flows; a live run with a key.

## Functional requirements
| Id | Priority | Requirement | Scenario |
|---|---|---|---|
| R1 | P1 | The system must import a Takeout archive given as a `.zip` file or an extracted folder, reading watch and search history in HTML or JSON form, and must report clearly when an archive contains no history. | S1 |
| R2 | P1 | HTML history must be converted into Takeout JSON records before any other processing, accepting every activity type (watched, searched, viewed post, visited, other) and recording ad markers ("From Google Ads") and ad watch times the way Takeout JSON does. | S1 |
| R3 | P1 | Each import belongs to an account. The system must suggest a label from the archive name, recognise a known account from the channel ID in the archive's channel file, and let the user rename accounts. | S1 |
| R4 | P1 | Activity must be deduplicated by event identity (account, activity kind, item, time to the second). The number of identical events kept is the highest number found in any single import. Importing an identical archive again must be detected and skipped. Different items at the same second must stay separate. | S3 |
| R5 | P2 | Events of the same account and item that appear in different imports, are each missing from the other import, and lie within that import's covered period, must be paired as possible re-timestamped duplicates: merged automatically within 10 minutes, offered for review between 10 minutes and 2 hours. Decisions must be reversible and survive rebuilds. | S3 |
| R6 | P1 | The overview must show, for all accounts or a chosen subset and an optional period: totals, activity over time (day, week, month, year), a weekday by hour pattern, YouTube versus YouTube Music share, per-account comparison, and top videos, channels and search terms. | S1 |
| R7 | P1 | A video table must list every watched video with total and per-account watch counts, first and last watch, and watches per year; it must filter by account, period, platform and text, sort by each column and page through results. A video page must show all its watches over time and per account. | S2 |
| R8 | P1 | Search insights must show top search terms with counts and first and last use, a search timeline, and the full search list, filterable like R7. | S2 |
| R9 | P2 | A channel table and channel page must show watch counts, videos watched and activity over time per channel. | S2 |
| R10 | P2 | With a user-provided YouTube Data API key the system must fetch video and channel details, store a new version only when details change (never deleting earlier versions), and offer downloads of items never fetched, of items older than N days (30 by default), of everything selected, of one item, and of unavailable items, showing the quota a download needs and stopping at a daily quota limit. | S4 |
| R11 | P2 | Videos and channels the API no longer returns must be marked unavailable, and as private or removed when the evidence distinguishes them, while keeping all earlier details. | S4 |
| R12 | P2 | For archived videos the system must store the main thumbnail and frame 1 at the best available size from 1280x720 down, frames 2 and 3 at 320x180 or lower, WebP before JPEG at each size, check them for changes, and keep every distinct version. For archived channels it must do the same for the profile picture and banner. Images not archived are shown directly from YouTube. | S4 |
| R13 | P2 | Which videos and channels are downloaded (details and images separately) must be set by composable rules (any, all, not) over watch count, period, account, channel, platform, pins, "everything" and "nothing", with a preview of matches, due items, quota or estimated size, and estimated time before starting. | S4 |
| R19 | P2 | Details and images must be downloaded only when the user starts a download after configuring its filters: never at startup, after an import or on a schedule. A running download must show its progress (overall and per step, counts, rate, time left, current item), be visible from every page, and be stoppable; starting again continues with what is left. | S4 |
| R14 | P2 | Where a title, channel name or image has changed, the latest must be shown with a change marker, and earlier versions must be viewable with the dates they were seen. | S4 |
| R15 | P1 | Ads, community posts, visits and other non-watch activity must be stored and counted per import but excluded from watch and search insights by default; ads can be included by a filter. | S1 |
| R16 | P1 | All data must live in one local library folder (default under the user's local application data, configurable), including a copy of every imported original archive. | S1 |
| R17 | P3 | The user must be able to create a backup snapshot of the databases and export archived images as files. | S4 |
| R18 | P1 | Times must be stored in UTC and shown, grouped and charted in a display time zone (default: the browser's). | S1 |
| R20 | P1 | Displays must treat YouTube Music as a property of the video: a video watched on YouTube Music at least once (any account, any time) is a music video, and the platform filter, the Music mark and the music share count every watch of it; stored events keep the platform of each view. | S1, S2 |
| R21 | P1 | Account filter chips must act as toggles over a selection that starts with every account selected; "All" shows active only when every account is selected, selects every account when it is not, and deselects every account when it is. | S1, S2 |
| R22 | P2 | The user must be able to reorder and recolor accounts directly in the Overview Accounts section as well as Settings. The user must also be able to set the theme mode, accent color and surface tone. | S1 |
| R23 | - | Replaced 2026-11-26 by N7 (a quality of every page, not a function); the Overview list layout it named is design, in [DESIGN.md](DESIGN.md). | - |
| R24 | P2 | Accent, surface tint and account tags must each support custom colors from a visual picker and hex input, alongside the existing presets. | S1 |
| R24 | P2 | The user must be able to rearrange the columns of the video table; the arrangement persists across visits. | S2 |
| R25 | P2 | The user must be able to resize the columns of the video table; the widths persist across visits and can be reset with the order. | S2 |
| R26 | P2 | Library result tables must load further results when nearing the end and support column order and widths per view. Added custom swatches must remain available across account and appearance pickers after reload. Period filters must display and accept year-month-day dates. | S1, S2 |
| R27 | P2 | Library result tables must scroll with the document and fit its width, including after column resizing. The video page must display its three additional preview frames alongside the main thumbnail. | S2 |
| R28 | P2 | The user must be able to apply a custom color independently of adding it as a reusable swatch, and remove saved swatches without changing colors already applied. The sidebar mark must follow the active accent. | S1 |
| R29 | P2 | Sidebar views remember filters and sorting while the app is open. Insight date fields accept a year or year and month and complete them to the selected period boundary. Videos can be filtered by minimum watches. | S1 |
| R30 | P2 | Tooltips use the app's appearance and support data colors. Timeline tooltips stay alongside the active bar when space allows, including near the chart edges. | S1 |
| R31 | P1 | Two events from the same ZIP must remain independent for near-duplicate review, including when byte-identical copies have distinct import records. | S1 |

## Non-functional requirements
| Id | Requirement | Measure |
|---|---|---|
| N1 | Local only: the server listens on the loopback address and sends nothing anywhere except requests to YouTube services the user has enabled (details, availability, images). | Server bound to 127.0.0.1; outbound calls only in the catalog and media components. |
| N2 | Responsive with the full data set (about 75,000 events, 36,000 videos). | Overview, video table and video page API responses under 500 ms; a 10,000-entry archive imports in under 30 s. |
| N3 | Archival safety: no operation deletes imported records, detail versions or image versions. Re-reading an import with a newer parser supersedes its earlier observations without deleting them. | Code review and tests; there is no delete path for these tables. |
| N4 | The API key is kept only in the project's git-ignored `.env` file (or the environment), and is never returned by the server, logged or committed. | Settings endpoint returns only where the key comes from; `.env` is in `.gitignore`. |
| N5 | Imports are atomic and errors are specific. | A failing archive leaves no partial import; errors name the file and record number. |
| N6 | Accessible, legible interface in light and dark themes at desktop widths (1280 px and up) and usable at 1024 px. | Browser check of each page in both themes. |
| N7 | Stable layout: a component whose size is known in advance (tiles, charts, list cards, headers, filter bar, table rows) keeps it while data loads or filters change. | No `layout-shift` entry in the browser on loading an insight page or changing a filter. |

## Constraints
- Windows 11 desktop, single user, local browser. Python 3.13 and Node.js 20.19 or newer.
- Input is Google Takeout only: YouTube offers no API for watch history.
- YouTube Data API quota: 10,000 units per day by default; every list call costs 1 unit.

## Out of scope
- Subscriptions, playlists, comments, live chats and other Takeout data.
- Vertical (Shorts) thumbnails, video or audio downloads.
- Hosting, multiple users, sign-in, access from other devices.
- Recovering details of already deleted videos from third-party archives.
- Automatic download of Takeout exports.

## Acceptance criteria
- [x] AC1 (R1, R2): Given the six HTML, one JSON and one history-free archive formats, when each is imported, then HTML and JSON imports produce events, and the history-free archive reports "no watch or search history found" and creates no events. Check: `uv run pytest tests/test_import.py`, plus importing the test subset in the app.
- [x] AC2 (R2): Given HTML entries of every activity type, when converted, then each yields a Takeout-JSON record; ad entries carry `details: [{"name": "From Google Ads"}]` and a `description`; watch and search records match their expected Takeout JSON form field by field. Check: `uv run pytest tests/test_takeout_html.py`.
- [x] AC3 (R4): Given an archive, when it is imported twice, then the second import is reported as already imported and totals do not change; when a trimmed copy with overlapping dates is imported as a different file, totals do not change; two different videos at the same second count as two watches. Check: `uv run pytest tests/test_dedup.py`.
- [x] AC4 (R4): Given one export containing the same video twice at the same second, when it is imported together with an overlapping export containing it once, then the video counts 2. Check: `uv run pytest tests/test_dedup.py`.
- [x] AC5 (R5): Given two exports of one account whose only difference is one watch shifted by 4 s and another by 5 min, then the first is merged automatically and the second is listed for review; undoing the merge restores two watches after a rebuild. Check: `uv run pytest tests/test_near_duplicates.py`.
- [x] AC6 (R6, R7, R8, R15): Given the test subset, when the overview, video table and search pages load, then totals equal the counts computed independently from the archives (ads excluded), and per-account filters change the figures accordingly. Check: `uv run pytest tests/test_insights.py` and browser check.
- [x] AC7 (R10): Given a mocked API, when details are fetched twice with unchanged data and once with a changed title, then two title versions exist, the first with an extended last-confirmed date; statistics rows are added only when values change; refresh selects only items older than the threshold. Check: `uv run pytest tests/test_catalog.py`.
- [x] AC8 (R11): Given a mocked API omitting a video and oEmbed answering 401 or 400, then the video is marked private or unavailable and its earlier details remain. Check: `uv run pytest tests/test_catalog.py`.
- [x] AC9 (R12): Given a mocked image server where 1280x720 WebP is missing but JPEG exists, then JPEG is stored; on revalidation a 304 only confirms, a new image adds a version, and a 404 marks the image gone while keeping it. Check: `uv run pytest tests/test_thumbnails.py`.
- [x] AC10 (R13): Given rules "watched at least 2 times OR channel X, but NOT account Y", when previewed, then the match count equals the expected set; "everything" matches all videos. Check: `uv run pytest tests/test_rules.py`.
- [x] AC11 (R14): Given a video with two title versions and two thumbnail versions, when its page opens, then the latest title and image are shown with a "changed" marker, and the history lists both with dates. Check: browser check on fixture data.
- [x] AC12 (R16, R17, R18): Given a library path, when the app imports, then the original archive is copied to `sources/`; a backup creates snapshot files; changing the display time zone changes hour-of-day grouping. Check: `uv run pytest tests/test_library.py`.
- [x] AC13 (N1, N4): The server binds to 127.0.0.1; the settings response contains no key value. Check: `uv run pytest tests/test_api.py`.
- [x] AC14 (N2): With the test subset, overview and video table responses are under 500 ms. Check: timing printed by `uv run pytest tests/test_insights.py -k timing`. Full data set (2026-11-26, all eight archives): overview 144 ms, video table 129 ms, video page 41 ms over HTTP; largest archive (37,645 records) imported in 11.2 s.
- [x] AC15 (N6): Each page renders without layout defects in light and dark themes at 1280 px and 1024 px. Check: browser pane screenshots.
- [x] AC16 (R19): Given a library with a key set, when the app starts and an archive is imported, then no details or images job exists; given a download stopped after one item, when started again, then only the remaining items run; a second download of the same kind is refused while one is queued or running. Check: `uv run pytest tests/test_api.py tests/test_downloads.py`.
- [x] AC17 (R13, R19): Given the Downloads page, when filters change, then the estimate updates; when a download runs, then the page shows overall and per-step progress, counts, rate, time left and the current item, the navigation shows the percentage, and Stop ends it keeping what was downloaded. Check: browser check on the test library with a real image download.
- [x] AC18 (R20): Given a video watched three times, once on YouTube Music, when filtered by Music, then it is listed with 3 watches and the Music mark, it is absent under YouTube, the overview counts 3 music-video watches, and the video page still lists each view's own platform. Check: `uv run pytest tests/test_api.py -k music`.
- [x] AC19 (R21): Given three accounts and no selection, when one account's chip is clicked, then it shows off and All shows inactive; clicking it again shows every chip and All active; clicking All then deselects every account and the pages show nothing. Check: browser check (chip states and URL), `uv run pytest tests/test_api.py -k empty_account`.
- [x] AC20 (R22, N6): Given the Settings page, when an accent, surface tone, mode, account color or order is chosen, then it applies at once on every page and survives a reload; every accent preset gives at least 4.5:1 for white text on the accent and for accent text on cards. Check: browser check, `uv run pytest tests/test_api.py -k display_settings`, contrast computed per preset.
- [x] AC21 (N7): Given the Overview, Videos, Channels, Searches and Settings pages, when each loads and when Include ads is toggled, then no layout shift is recorded and every Overview section keeps one height; video table rows with and without marks (Music, availability, changed title) have the same height. Check: browser `layout-shift` entries and sampled element heights.
- [x] AC22 (R6, R22): At 1024 and 1600 CSS pixels on Windows, with long account names and more than ten entries, Overview lists fit without horizontal overflow and show ten complete rows before scrolling. Ranked lists load more as they scroll. Dragging an account by its handle previews the new order, dropping keeps the displayed order while saving, and Escape cancels. A failed save restores the previous order and shows an error. Keyboard and button controls also reorder accounts. Choosing a swatch updates its account across views and survives a reload. Account controls remain available when filters exclude an account. Check: browser with a synthetic library in both themes.
- [x] AC23 (R6, R22, R24): In Overview, Accounts uses the same ranked rows and proportional watch fill as the other cards, with compact scrollbars. In Settings, custom accent and surface pickers change the theme after Apply and survive reload. An account tag accepts a custom color from Overview and Settings and uses it across views after reload. Escape discards uncommitted color edits. Existing presets remain selectable and primary actions stay legible in light and dark. Check: Edge at 1024 and 1600 px, and `uv run pytest tests/test_api.py`.
- [x] AC22 (R7): Given the video table, when each column header (Video, Watches, Accounts, First watched, Last watched) is clicked and clicked again, then rows sort by that column descending and ascending (Video alphabetically, ignoring case, ascending first). Check: `uv run pytest tests/test_api.py -k sorts`, browser check of header clicks.
- [x] AC23 (R24): Given the video table, when a header is dragged onto another or moved with Alt+Left or Alt+Right, then the column and its cells move there, the order survives a reload, and Reset columns restores the default. Check: browser check.
- [x] AC24 (R25): Given the video table, when a header boundary is dragged or Alt+Shift+Left or Alt+Shift+Right is pressed on a header, the selected column and its neighbor share their available width. The other columns keep their widths, the widths survive a reload, and Reset columns restores the defaults. Check: browser check.
- [x] AC25 (R22, R26): In Edge, scrollbars clear row fills. Opening an account rename keeps the row and column geometry stable. Two added colors survive reload and can be selected in Overview, Settings account colors and the accent picker. Platform precedes period and typed dates use year-month-day. Scrolling each library result view appends rows, and changing filters loads a new result set. Column move, resize and reset work independently in each view. Check: browser at 1024 and 1600 px with a multi-page library.
- [x] AC26 (R22, R27): At 1024 and 1600 px, scrolling the document adds library rows with no inner scroll limit or horizontal scrollbar. Columns still resize and stay fitted with saved custom widths. Video details show three stable frame previews with archived images preferred. The account grip stays transparent on hover and the drag keeps the proportional row fill without a border. Check: Edge with synthetic data.
- [x] AC27 (R28): Save applies a custom color without adding a swatch. Add color keeps the editor open and adds a reusable swatch. Delete is reachable from the mouse or keyboard context menu and survives reload without changing the active color. Preset and custom accents recolor the sidebar mark. Check: Edge with synthetic data.
- [x] AC28 (R6, R22): Ranked scrollbars sit closer to the outer card edge and leave the original gap between the rows and thumb. Account rows and controls keep their appearance while a drop saves. Successful saves update the order with no extra settings fetch. Check: Edge at 1024 and 1600 px with a delayed synthetic save.
- [x] AC29 (R29): Sidebar navigation restores the previous search, filters and sort for each list. From `2021-` completes to `2021-01-01` and To `2020-02` completes to `2020-02-29`. The minimum watch filter affects video totals and page results within the current selection.
- [x] AC30 (R30): Chart callouts flip smoothly beside bars at the right edge and retain account colors. Shared tooltips open on hover or keyboard focus and dismiss with Escape.
- [x] AC31 (R31): A near-duplicate rebuild excludes same-ZIP pairs and retains eligible pairs between distinct ZIPs. A normal repeat import of the same ZIP leaves totals and review counts unchanged.

## Open questions
- Resolved 2026-11-26 (live check): oEmbed answers 403 for private videos and 404 for all other unavailable ones (deleted and terminated are not distinguishable); the deprecated banner field still returns a URL for most channels. See history record 2026-11-26-m2-live-checks.
- Whether profile picture and banner URLs change when the image changes, or stay the same with new content, is not known; investigation I1 in [PLAN.md](PLAN.md).

## Changing this specification
Requirement changes need the user's agreement. Record the reason as a history record and, if an earlier
requirement is replaced, say which one. Do not edit requirement ids; add new ones.
