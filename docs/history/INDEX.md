# History index

One line per record in `records/`, oldest first. Format and rules: [README.md](README.md).
Read this first, then open only the records you need.

<!-- history-index:start -->
- 2026-11-26 | decision | [API key in the project's .env file, not the Credential Manager](records/2026-11-26-api-key-in-dotenv.md) - The app reads YOUTUBE_DATA_API_V3_KEY from the git-ignored .env; the Windows Credential Manager and keyring are dropped [tags: security, catalog]
- 2026-11-26 | decision | [Tauri shell and Rust backend reviewed, not adopted](records/2026-11-26-desktop-shell-and-rust-reviewed.md) - The local server in a browser stays; Tauri would mainly remove the open port, and a Rust backend would not speed up the parts that take time [tags: architecture, stack, performance, security]
- 2026-11-26 | decision | [Parallel requests for downloads, configurable per download](records/2026-11-26-download-concurrency.md) - Details run 8 API calls at once and images 12 by default, set per download next to its filters; chosen by rule of thumb from network-dependent measurements [tags: performance, images, catalog]
- 2026-11-26 | decision | [Duplicate windows widened to 10 minutes automatic, 2 hours review](records/2026-11-26-duplicate-windows.md) - Cross-export pairs merge automatically up to 10 min apart and go to review up to 2 h; the defaults were 10 s and 10 min [tags: data, import]
- 2026-11-26 | decision | [Event identity and deduplication](records/2026-11-26-event-identity-and-deduplication.md) - Observations plus derived events keyed by account, kind, item and second; multiplicity max per import; union with near-duplicate pairing [tags: data, import]
- 2026-11-26 | finding | [Full data set import and insight query performance](records/2026-11-26-full-dataset-performance.md) - All eight archives import correctly (60,232 watches, 15,038 searches, 36,053 videos); the overview took 982 ms until covering indexes and grouped scans brought it to about 50 ms [tags: performance, data, import]
- 2026-11-26 | decision | [HTML conversion](records/2026-11-26-html-conversion.md) - Takeout HTML is converted to Takeout JSON records first, accepting all activity types and recording ads as JSON does [tags: import]
- 2026-11-26 | decision | [Image archive](records/2026-11-26-image-archive.md) - Rule-selected image archive in thumbnails.sqlite with ETag revalidation; YouTube hotlinks for the rest [tags: media]
- 2026-11-26 | finding | [Legacy app history rebuilt as Takeout JSON and imported](records/2026-11-26-legacy-history-import.md) - July 2025 exports kept by the legacy app were rebuilt as Takeout JSON zips; 2,154 events missing from newer exports and three new accounts were imported without duplicates [tags: import, data]
- 2026-11-26 | finding | [Live checks against YouTube services (milestone M2)](records/2026-11-26-m2-live-checks.md) - Key works; subset details took 99 units in 47 s; oEmbed 403 means private, 404 unavailable; banners need =s0 for full size; images run four at a time without throttling [tags: images, catalog, performance]
- 2026-11-26 | decision | [Downloads start only by hand, on saved filters, with live progress](records/2026-11-26-manual-downloads.md) - The hourly scheduler and after-import refresh are removed; details and images download only when started on the Downloads page [tags: catalog, images, jobs, ui]
- 2026-11-26 | decision | [Stack and hosting](records/2026-11-26-stack-and-hosting.md) - Local FastAPI + SQLite server with a React/Vite frontend on 127.0.0.1; nothing hosted [tags: architecture, stack]
- 2026-11-26 | finding | [Takeout repeats events across history files](records/2026-11-26-takeout-repeated-events.md) - Ads appear in both watch and search history files of one export; multiplicity is now counted per history file [tags: import, data]
- 2026-11-26 | decision | [Versioned catalog](records/2026-11-26-versioned-catalog.md) - Insert-on-change details split by rate of change, never deleted, 30-day refresh; Takeout titles read from observations [tags: data, catalog]
<!-- history-index:end -->
