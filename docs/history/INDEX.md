# History index

One line per record in `records/`, oldest first. Format and rules: [README.md](README.md).
Read this first, then open only the records you need.

<!-- history-index:start -->
- 2026-11-26 | decision | [Downloads start only by hand, on saved filters, with live progress](records/2026-11-26-manual-downloads.md) - The hourly scheduler and after-import refresh are removed; details and images download only when started on the Downloads page [tags: catalog, images, jobs, ui]
- 2026-11-26 | decision | [Event identity and deduplication](records/2026-11-26-event-identity-and-deduplication.md) - Observations plus derived events keyed by account, kind, item and second; multiplicity max per import; union with near-duplicate pairing [tags: data, import]
- 2026-11-26 | decision | [HTML conversion](records/2026-11-26-html-conversion.md) - Takeout HTML is converted to Takeout JSON records first, accepting all activity types and recording ads as JSON does [tags: import]
- 2026-11-26 | finding | [Live checks against YouTube services (milestone M2)](records/2026-11-26-m2-live-checks.md) - Real image downloads on the test subset; one at a time was 2.3 s per video, four in flight 0.6-0.7 s, no throttling. API checks wait for the key [tags: images, catalog, performance]
- 2026-11-26 | decision | [Image archive](records/2026-11-26-image-archive.md) - Rule-selected image archive in thumbnails.sqlite with ETag revalidation; YouTube hotlinks for the rest [tags: media]
- 2026-11-26 | decision | [Stack and hosting](records/2026-11-26-stack-and-hosting.md) - Local FastAPI + SQLite server with a React/Vite frontend on 127.0.0.1; nothing hosted [tags: architecture, stack]
- 2026-11-26 | finding | [Takeout repeats events across history files](records/2026-11-26-takeout-repeated-events.md) - Ads appear in both watch and search history files of one export; multiplicity is now counted per history file [tags: import, data]
- 2026-11-26 | decision | [Versioned catalog](records/2026-11-26-versioned-catalog.md) - Insert-on-change details split by rate of change, never deleted, 30-day refresh; Takeout titles read from observations [tags: data, catalog]
<!-- history-index:end -->
