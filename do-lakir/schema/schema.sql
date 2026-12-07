-- Do Lakir astrology knowledge engine - Stage 1 schema
-- PostgreSQL 15+ with pgvector.
--
-- Design rule: book knowledge and user charts never mix. This schema holds the
-- knowledge side only. Calculated charts, transits and dashas live in a separate
-- schema and are joined at query time.

CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE books (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug            text UNIQUE NOT NULL,
    title           text NOT NULL,
    author          text,
    publisher       text,
    published_year  integer,
    edition         text,
    tradition       text NOT NULL,
    language        text NOT NULL,
    source_file     text,
    source_bytes    bigint,
    source_sha256   text NOT NULL,
    page_count      integer,
    extraction_mode text,
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE chapters (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    book_id     uuid NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    parent_id   uuid REFERENCES chapters(id) ON DELETE CASCADE,
    slug        text NOT NULL,
    title       text NOT NULL,
    ordinal     integer NOT NULL,
    start_page  integer,
    end_page    integer,
    UNIQUE (book_id, slug)
);

CREATE TABLE book_pages (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    book_id       uuid NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    chapter_id    uuid REFERENCES chapters(id) ON DELETE SET NULL,
    pdf_page      integer NOT NULL,
    printed_page  text,
    content       text NOT NULL,
    char_count    integer GENERATED ALWAYS AS (length(content)) STORED,
    quote_sha256  text NOT NULL,
    search_vector tsvector GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED,
    UNIQUE (book_id, pdf_page)
);

CREATE TABLE concepts (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    book_id     uuid REFERENCES books(id) ON DELETE CASCADE,
    slug        text NOT NULL,
    name        text NOT NULL,
    kind        text NOT NULL,
    description text,
    aliases     text[] NOT NULL DEFAULT '{}',
    UNIQUE (book_id, slug)
);

CREATE TABLE rules (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    book_id           uuid NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    chapter_id        uuid REFERENCES chapters(id) ON DELETE SET NULL,
    rule_ref          text NOT NULL,
    yoga_no           integer,
    name              text NOT NULL,
    tradition         text NOT NULL,
    system            text NOT NULL,
    category          text[] NOT NULL DEFAULT '{}',
    subjects          text[] NOT NULL DEFAULT '{}',
    definition        text,
    definition_scope  text,
    interpretation    jsonb NOT NULL DEFAULT '{}'::jsonb,
    remarks           text,
    confidence        numeric(3,2) NOT NULL DEFAULT 0.00,
    extraction_method text NOT NULL,
    needs_review      boolean NOT NULL DEFAULT true,
    validated         boolean NOT NULL DEFAULT false,
    source_page_start integer,
    source_page_end   integer,
    definition_sha256 text,
    search_vector     tsvector GENERATED ALWAYS AS (
        to_tsvector('simple', coalesce(name, '') || ' ' || coalesce(definition, '') || ' ' || coalesce(remarks, ''))
    ) STORED,
    created_at        timestamptz NOT NULL DEFAULT now(),
    UNIQUE (book_id, rule_ref)
);

CREATE TABLE rule_conditions (
    id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    rule_id   uuid NOT NULL REFERENCES rules(id) ON DELETE CASCADE,
    ordinal   integer NOT NULL,
    kind      text NOT NULL,
    planet    text,
    house     integer,
    sign      text,
    reference text,
    relation  text,
    state     text,
    text_form text,
    evidence  text
);

CREATE TABLE rule_exceptions (
    id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    rule_id   uuid NOT NULL REFERENCES rules(id) ON DELETE CASCADE,
    ordinal   integer NOT NULL,
    kind      text NOT NULL,
    cue       text,
    body      text NOT NULL,
    evidence_page integer
);

CREATE TABLE sources (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    rule_id       uuid NOT NULL REFERENCES rules(id) ON DELETE CASCADE,
    book_id       uuid NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    pdf_page      integer NOT NULL,
    printed_page  text,
    chapter_title text,
    quote         text,
    quote_sha256  text,
    citation      text NOT NULL
);

CREATE TABLE relationships (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    book_id      uuid NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    from_rule_id uuid REFERENCES rules(id) ON DELETE CASCADE,
    to_rule_id   uuid REFERENCES rules(id) ON DELETE CASCADE,
    from_concept uuid REFERENCES concepts(id) ON DELETE CASCADE,
    to_concept   uuid REFERENCES concepts(id) ON DELETE CASCADE,
    kind         text NOT NULL,
    note         text
);

CREATE TABLE validation_records (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    rule_id         uuid NOT NULL REFERENCES rules(id) ON DELETE CASCADE,
    validator       text NOT NULL,
    status          text NOT NULL CHECK (status IN ('passed', 'warning', 'failed', 'skipped')),
    checks          jsonb NOT NULL DEFAULT '{}'::jsonb,
    issues          text[] NOT NULL DEFAULT '{}',
    human_validated boolean NOT NULL DEFAULT false,
    validated_at    timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE knowledge_chunks (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    book_id       uuid NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    chapter_id    uuid REFERENCES chapters(id) ON DELETE SET NULL,
    chunk_ref     text NOT NULL,
    pdf_page      integer NOT NULL,
    printed_page  text,
    content       text NOT NULL,
    approx_tokens integer,
    quote_sha256  text NOT NULL,
    embedding     vector(1024),
    search_vector tsvector GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED,
    UNIQUE (book_id, chunk_ref)
);

CREATE INDEX book_pages_search_idx ON book_pages USING gin (search_vector);
CREATE INDEX rules_search_idx ON rules USING gin (search_vector);
CREATE INDEX rules_category_idx ON rules USING gin (category);
CREATE INDEX rules_needs_review_idx ON rules (needs_review) WHERE needs_review;
CREATE INDEX knowledge_chunks_search_idx ON knowledge_chunks USING gin (search_vector);
CREATE INDEX knowledge_chunks_embedding_idx ON knowledge_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX rule_conditions_kind_idx ON rule_conditions (kind, planet, house);
CREATE INDEX sources_rule_idx ON sources (rule_id);
CREATE INDEX validation_status_idx ON validation_records (status);

CREATE VIEW rule_evidence AS
SELECT r.id,
       r.rule_ref,
       r.yoga_no,
       r.name,
       r.category,
       r.definition,
       r.interpretation,
       r.confidence,
       r.needs_review,
       s.citation,
       s.pdf_page,
       s.printed_page
FROM rules r
JOIN sources s ON s.rule_id = r.id;

-- Personalisation lives in its own schema so book knowledge and computed charts
-- can only meet in a query, never in storage.
CREATE SCHEMA IF NOT EXISTS personal;

CREATE TABLE personal.profiles (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    external_ref  text UNIQUE NOT NULL,
    birth_date    date NOT NULL,
    birth_time    time,
    timezone      text,
    latitude      numeric(9,6),
    longitude     numeric(9,6),
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE personal.charts (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id  uuid NOT NULL REFERENCES personal.profiles(id) ON DELETE CASCADE,
    tradition   text NOT NULL,
    engine      text NOT NULL,
    engine_version text,
    payload     jsonb NOT NULL,
    computed_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (profile_id, tradition, engine)
);

CREATE TABLE personal.periods (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id uuid NOT NULL REFERENCES personal.profiles(id) ON DELETE CASCADE,
    chart_id   uuid REFERENCES personal.charts(id) ON DELETE CASCADE,
    system     text NOT NULL,
    label      text NOT NULL,
    starts_at  timestamptz,
    ends_at    timestamptz,
    payload    jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS personal.queries (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id  uuid NOT NULL REFERENCES personal.profiles(id) ON DELETE CASCADE,
    chart_id    uuid,
    question    text NOT NULL,
    as_of       timestamptz,
    tradition   text,
    verdicts    jsonb NOT NULL DEFAULT '{}'::jsonb,
    evidence    jsonb NOT NULL DEFAULT '[]'::jsonb,
    answer      text,
    provider    text,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS queries_profile_idx ON personal.queries(profile_id, created_at DESC);
