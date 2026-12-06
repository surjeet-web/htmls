-- File-backed mirror of the `personal` schema in schema.sql.
--
-- The PostgreSQL definition is the production target; this file exists so the
-- personalization layer runs without a database server and so the two definitions can be
-- diffed. Column names and semantics are kept identical apart from the type mapping:
-- uuid -> TEXT, jsonb -> JSON text, timestamptz -> TEXT in ISO-8601 UTC.
--
-- Nothing here stores book knowledge. Calculated chart data never joins to a rule
-- table; the join happens in memory at query time, which is the whole point of keeping
-- the personal schema in a separate schema and a separate file.

CREATE TABLE IF NOT EXISTS profiles (
    id            TEXT PRIMARY KEY,
    external_ref  TEXT UNIQUE NOT NULL,
    birth_date    TEXT NOT NULL,
    birth_time    TEXT,
    timezone      TEXT,
    utc_offset    TEXT,
    latitude      REAL,
    longitude     REAL,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS charts (
    id            TEXT PRIMARY KEY,
    profile_id    TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    tradition     TEXT NOT NULL,
    engine        TEXT NOT NULL,
    engine_version TEXT,
    input_hash    TEXT NOT NULL,
    payload       TEXT NOT NULL,
    computed_at   TEXT NOT NULL,
    UNIQUE (profile_id, tradition, engine)
);

CREATE TABLE IF NOT EXISTS periods (
    id         TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    chart_id   TEXT REFERENCES charts(id) ON DELETE CASCADE,
    system     TEXT NOT NULL,
    label      TEXT NOT NULL,
    starts_at  TEXT,
    ends_at    TEXT,
    payload    TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS charts_profile_idx ON charts(profile_id);
CREATE INDEX IF NOT EXISTS periods_profile_idx ON periods(profile_id);
CREATE INDEX IF NOT EXISTS periods_window_idx ON periods(starts_at, ends_at);

CREATE TABLE IF NOT EXISTS queries (
    id           TEXT PRIMARY KEY,
    profile_id   TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    chart_id     TEXT,
    question     TEXT NOT NULL,
    as_of        TEXT,
    tradition    TEXT,
    verdicts     TEXT NOT NULL DEFAULT '{}',
    evidence     TEXT NOT NULL DEFAULT '[]',
    answer       TEXT,
    provider     TEXT,
    created_at   TEXT NOT NULL
);
