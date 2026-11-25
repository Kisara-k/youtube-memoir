"""Schema migrations for the three library databases. Append new migrations; never edit old ones."""

HISTORY = [
    """
    CREATE TABLE accounts(
        id INTEGER PRIMARY KEY,
        label TEXT NOT NULL UNIQUE,
        channel_id TEXT UNIQUE,
        channel_title TEXT,
        created_at INTEGER NOT NULL
    );
    CREATE TABLE imports(
        id INTEGER PRIMARY KEY,
        account_id INTEGER NOT NULL REFERENCES accounts(id),
        fingerprint TEXT NOT NULL UNIQUE,
        source_name TEXT NOT NULL,
        source_sha256 TEXT NOT NULL,
        source_file TEXT NOT NULL,
        export_time INTEGER NOT NULL,
        imported_at INTEGER NOT NULL,
        channel_id TEXT,
        active_run_id INTEGER,
        summary TEXT NOT NULL
    );
    CREATE TABLE parse_runs(
        id INTEGER PRIMARY KEY,
        import_id INTEGER NOT NULL REFERENCES imports(id),
        parser_version INTEGER NOT NULL,
        created_at INTEGER NOT NULL,
        files TEXT NOT NULL
    );
    CREATE TABLE coverage(
        run_id INTEGER NOT NULL REFERENCES parse_runs(id),
        kind TEXT NOT NULL,
        min_s INTEGER NOT NULL,
        max_s INTEGER NOT NULL,
        records INTEGER NOT NULL,
        PRIMARY KEY(run_id, kind)
    );
    CREATE TABLE observations(
        id INTEGER PRIMARY KEY,
        run_id INTEGER NOT NULL REFERENCES parse_runs(id),
        source TEXT NOT NULL,            -- history file the record came from: 'watch' or 'search'
        seq INTEGER NOT NULL,
        kind TEXT NOT NULL,
        item_key TEXT NOT NULL,
        time_s INTEGER NOT NULL,
        time_ms INTEGER,
        video_id TEXT,
        title TEXT,
        url TEXT,
        channel_id TEXT,
        channel_name TEXT,
        platform TEXT NOT NULL,
        is_ad INTEGER NOT NULL,
        raw TEXT NOT NULL
    );
    CREATE INDEX observations_run ON observations(run_id);
    CREATE INDEX observations_video ON observations(video_id) WHERE video_id IS NOT NULL;
    CREATE INDEX observations_channel ON observations(channel_id) WHERE channel_id IS NOT NULL;

    CREATE TABLE events(
        id INTEGER PRIMARY KEY,
        account_id INTEGER NOT NULL REFERENCES accounts(id),
        kind TEXT NOT NULL,
        item_key TEXT NOT NULL,
        time_s INTEGER NOT NULL,
        multiplicity INTEGER NOT NULL,
        time_ms INTEGER,
        video_id TEXT,
        title TEXT,
        channel_id TEXT,
        channel_name TEXT,
        platform TEXT NOT NULL,
        is_ad INTEGER NOT NULL,
        import_ids TEXT NOT NULL,
        newest_export INTEGER NOT NULL,
        merged_into INTEGER,
        local_day TEXT NOT NULL,
        local_hour INTEGER NOT NULL,
        local_weekday INTEGER NOT NULL,
        UNIQUE(account_id, kind, item_key, time_s)
    );
    CREATE INDEX events_kind_time ON events(kind, time_s);
    CREATE INDEX events_video ON events(video_id, account_id) WHERE video_id IS NOT NULL;
    CREATE INDEX events_channel ON events(channel_id) WHERE channel_id IS NOT NULL;
    CREATE INDEX events_item ON events(kind, item_key);
    CREATE INDEX events_day ON events(kind, local_day);

    CREATE TABLE near_pairs(
        account_id INTEGER NOT NULL,
        kind TEXT NOT NULL,
        item_key TEXT NOT NULL,
        time_a INTEGER NOT NULL,
        time_b INTEGER NOT NULL,
        distance INTEGER NOT NULL,
        status TEXT NOT NULL,
        PRIMARY KEY(account_id, kind, item_key, time_a, time_b)
    );
    CREATE TABLE merge_decisions(
        account_id INTEGER NOT NULL,
        kind TEXT NOT NULL,
        item_key TEXT NOT NULL,
        time_a INTEGER NOT NULL,
        time_b INTEGER NOT NULL,
        decision TEXT NOT NULL CHECK (decision IN ('merge', 'keep')),
        decided_at INTEGER NOT NULL,
        PRIMARY KEY(account_id, kind, item_key, time_a, time_b)
    );
    CREATE TABLE pins(
        entity_type TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        created_at INTEGER NOT NULL,
        PRIMARY KEY(entity_type, entity_id)
    );
    CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE archive_rules(
        target TEXT PRIMARY KEY,
        rule TEXT NOT NULL,
        updated_at INTEGER NOT NULL
    );
    CREATE TABLE jobs(
        id INTEGER PRIMARY KEY,
        kind TEXT NOT NULL,
        params TEXT NOT NULL,
        state TEXT NOT NULL,
        created_at INTEGER NOT NULL,
        started_at INTEGER,
        finished_at INTEGER,
        done INTEGER NOT NULL DEFAULT 0,
        total INTEGER NOT NULL DEFAULT 0,
        message TEXT,
        result TEXT
    );
    """,
    # 2: downloads are started by hand and report phases, counters and the current item.
    """
    ALTER TABLE jobs ADD COLUMN progress TEXT;
    DELETE FROM settings WHERE key IN ('auto_refresh', 'thumbnails_enabled');
    """,
    # 3: covering indexes for insights, one per grouping (video, channel, day, search term), so totals
    # and tables are ordered index scans without table reads. Measured on the full data set (75k
    # events): overview 982 -> 51 ms, video table 336 -> 42 ms. No ANALYZE: with statistics the
    # planner chose the unique (account, kind, ...) index and got slower.
    """
    CREATE INDEX events_kind_video ON events(kind, video_id, merged_into, is_ad, account_id, local_day,
        platform, time_s, multiplicity);
    CREATE INDEX events_kind_channel ON events(kind, channel_id, merged_into, is_ad, account_id, local_day,
        platform, video_id, time_s, multiplicity);
    DROP INDEX events_day;
    CREATE INDEX events_kind_day ON events(kind, local_day, merged_into, is_ad, account_id, platform,
        multiplicity);
    CREATE INDEX events_kind_term ON events(kind, lower(item_key), merged_into, is_ad, account_id,
        local_day, platform, time_s, multiplicity);
    """,
]

CATALOG = [
    """
    CREATE TABLE entities(
        entity_type TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        first_seen INTEGER NOT NULL,
        last_fetched INTEGER,
        availability TEXT NOT NULL DEFAULT 'unknown',
        PRIMARY KEY(entity_type, entity_id)
    );
    CREATE INDEX entities_fetch ON entities(entity_type, last_fetched);
    CREATE TABLE versions(
        id INTEGER PRIMARY KEY,
        entity_type TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        grp TEXT NOT NULL,
        hash TEXT NOT NULL,
        payload TEXT NOT NULL,
        first_seen INTEGER NOT NULL,
        last_confirmed INTEGER NOT NULL,
        source TEXT NOT NULL
    );
    CREATE INDEX versions_lookup ON versions(entity_type, entity_id, grp, first_seen);
    -- Denormalized current values for fast joins; rewritten from versions after each fetch.
    CREATE TABLE video_current(
        video_id TEXT PRIMARY KEY,
        title TEXT,
        channel_id TEXT,
        channel_title TEXT,
        published_at TEXT,
        duration_s INTEGER,
        category_id TEXT,
        view_count INTEGER,
        like_count INTEGER,
        availability TEXT NOT NULL,
        title_versions INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE channel_current(
        channel_id TEXT PRIMARY KEY,
        title TEXT,
        handle TEXT,
        avatar_url TEXT,
        banner_url TEXT,
        subscriber_count INTEGER,
        video_count INTEGER,
        availability TEXT NOT NULL,
        name_versions INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE quota(day TEXT PRIMARY KEY, units INTEGER NOT NULL);
    """,
]

THUMBNAILS = [
    """
    CREATE TABLE blobs(
        sha256 TEXT PRIMARY KEY,
        mime TEXT NOT NULL,
        width INTEGER,
        height INTEGER,
        size INTEGER NOT NULL,
        data BLOB NOT NULL
    );
    CREATE TABLE image_slots(
        owner_type TEXT NOT NULL,
        owner_id TEXT NOT NULL,
        slot TEXT NOT NULL,
        url TEXT,
        etag TEXT,
        state TEXT NOT NULL,
        current_version INTEGER,
        last_checked INTEGER NOT NULL,
        PRIMARY KEY(owner_type, owner_id, slot)
    );
    CREATE TABLE image_versions(
        id INTEGER PRIMARY KEY,
        owner_type TEXT NOT NULL,
        owner_id TEXT NOT NULL,
        slot TEXT NOT NULL,
        variant TEXT NOT NULL,
        format TEXT NOT NULL,
        url TEXT NOT NULL,
        etag TEXT,
        sha256 TEXT NOT NULL REFERENCES blobs(sha256),
        width INTEGER,
        height INTEGER,
        first_seen INTEGER NOT NULL,
        last_confirmed INTEGER NOT NULL
    );
    CREATE INDEX image_versions_owner ON image_versions(owner_type, owner_id, slot, first_seen);
    CREATE VIEW image_files AS
        SELECT v.owner_type || 's/' || v.owner_id || '/' || v.slot || '_' ||
               coalesce(v.width, 0) || 'x' || coalesce(v.height, 0) || '_' ||
               strftime('%Y-%m-%d', v.first_seen, 'unixepoch') || '_' ||
               substr(v.sha256, 1, 8) || '.' || v.format AS path,
               v.owner_type, v.owner_id, v.slot, v.first_seen, b.size, b.data
        FROM image_versions v JOIN blobs b ON b.sha256 = v.sha256;
    """,
]
